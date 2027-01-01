import json
from textwrap import indent

from datenstrecke.core.code import Code
from datenstrecke.learning.algorithms import BY_ESTIMATOR
from datenstrecke.learning.cells import call, define
from datenstrecke.learning.columns import Column
from datenstrecke.learning.estimators import BOOSTERS, package_of
from datenstrecke.learning.fitting import COUNTED, stops_early
from datenstrecke.learning.natives import natives_of
from datenstrecke.learning.preparation import MODULES, Preparer, Written
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.learning.stopping import limited


class MemberWriter:
    """Writes the functions that fit one estimator: what `member_fit` does, without what this member does not need."""

    def __init__(self, recipe: Recipe, task: str, columns: list[Column]) -> None:
        self.recipe, self.columns, self.classes = recipe, columns, task == "classification"
        self.used: set[str] = set()
        """The names that the steps of all members are made of."""

    def write(self, name: str, member: Member) -> list[str]:
        """The function `name`, and before it the ones that it needs."""
        if ":" in member.estimator:
            arguments = "".join(f", {key}={value!r}" for key, value in member.params.items())
            body = f"return {member.estimator.split(':')[1]}(inputs(rows), rows[TARGET]{arguments})"
            return [f"def {name}(rows: pl.DataFrame) -> Any:\n    {body}\n"]
        counted = self.classes and package_of(member.estimator) in COUNTED
        lines = [*self.prepared(member), *self.weighed(), *self.fitted(member)]
        ending = self.named(member) if counted else ["return fitted"]
        if not stops_early(member, self.recipe):
            return [define(name, "rows: pl.DataFrame", [*lines, *ending])]
        rule = self.recipe.validation.once()
        found = [
            "# How many trees are enough is seen on rows that are held out for it.",
            f"[(rest, held)] = divide(rows, {rule.holdout}, None)",
            f"fitted = {name}_watched(rows, **trees_best({name}_watched(rest, held)[-1]))",
        ]
        watched = "rows: pl.DataFrame, held: pl.DataFrame | None = None, **more: Any"
        return [
            define(f"{name}_watched", watched, [*lines, "return fitted"]),
            define(name, "rows: pl.DataFrame", [*found, *ending]),
        ]

    def prepared(self, member: Member) -> list[str]:
        """The table that the estimator learns from."""
        algorithm, tools = BY_ESTIMATOR.get(member.estimator), Written()
        preparer = Preparer(
            tools,
            Code("table"),
            package=package_of(member.estimator),
            scaled=bool(algorithm and algorithm.scaled),
            classes=self.classes,
            seed=self.recipe.seed,
        )
        steps = "".join(f"        {step!r},\n" for step in preparer.steps(self.columns))
        self.used |= tools.used
        lines = [
            "from sklearn.compose import ColumnTransformer",
            *(f"from {MODULES[name]} import {name}" for name in tools.used if "sklearn" in MODULES[name]),
            "table, labels = inputs(rows), rows[TARGET].to_numpy()",
            f"prepare = ColumnTransformer(\n    [\n{steps}    ],\n    verbose_feature_names_out=False,\n)",
            "prepared = prepare.fit_transform(table, labels)",
        ]
        if self.recipe.select:
            best = None if self.recipe.select == "useful" else self.recipe.select
            given = f"best={best}, classes={self.classes}, seed={self.recipe.seed}"
            lines += [
                f"chooser = columns_choose(prepared, labels, {given})",
                "prepared = chooser.transform(prepared)",
            ]
        return lines

    def weighed(self) -> list[str]:
        """How much each row counts."""
        recipe = self.recipe
        lines = [f"weights = rows[{recipe.weight!r}].to_numpy()"] if recipe.weight else []
        if recipe.balance == "weights":
            lines.append("from sklearn.utils.class_weight import compute_sample_weight")
            factor = " * weights" if recipe.weight else ""
            lines.append(f'weights = compute_sample_weight("balanced", labels){factor}')
        elif recipe.balance:
            given = f"{'weights' if recipe.weight else None}, smote={recipe.balance == 'smote'}, seed={recipe.seed}"
            lines.append(f"prepared, labels, weights = oversample(prepared, labels, {given})")
        return lines

    def fitted(self, member: Member) -> list[str]:
        """The estimator, and the whole pipeline as `fitted`."""
        recipe, package, name = self.recipe, package_of(member.estimator), member.estimator.split(".")[-1]
        stops, counted = stops_early(member, recipe), self.classes and package in COUNTED
        values = {**member.fixed, **member.params}
        params = {key: repr(value) for key, value in (limited(member.estimator, values) if stops else values).items()}
        lines, given, natives = [], [], natives_of(self.columns, package)
        if recipe.monotonic or natives:
            names = "prepare.get_feature_names_out()"
            lines.append(f"names = {f'chooser.get_feature_names_out({names})' if recipe.select else names}")
        if recipe.monotonic:
            signs = {key: 1 if way == "increasing" else -1 for key, way in recipe.monotonic.items()}
            lines.append(f"signs = {json.dumps(signs, ensure_ascii=False)}")
            lines.append("constraints = [signs.get(column, 0) for column in names]")
            key = "monotone_constraints" if package in BOOSTERS else "monotonic_cst"
            params[key] = "tuple(constraints)" if package == "xgboost" else "constraints"
        if natives and package == "xgboost":
            params["enable_categorical"] = "True"
            params["feature_types"] = f"['c' if column in {natives} else 'q' for column in names]"
        elif natives:
            lines.append(f"places = [place for place, column in enumerate(names) if column in {natives}]")
            if package == "catboost":
                params["cat_features"] = "places"
            else:
                given.append("categorical_feature=places")
        if counted or (stops and self.classes):
            lines.append("known = np.unique(labels)")
        if counted:
            lines.append("labels = np.searchsorted(known, labels)")
        if stops:
            listed = "".join(f"    {key!r}: {value},\n" for key, value in params.items())
            lines += [f"params = {{\n{listed}}}", f"estimator = {name}(**(params | more))", *self.watched(counted)]
            given.append("**watched")
        else:
            lines.append(f"estimator = {call(name, params)}")
        algorithm = BY_ESTIMATOR.get(member.estimator)
        if algorithm and not algorithm.graded:
            lines.append("from sklearn.calibration import CalibratedClassifierCV")
            lines.append("estimator = CalibratedClassifierCV(estimator, ensemble=False)")
        if recipe.weight or recipe.balance == "weights":
            given.insert(0, "sample_weight=weights")
        lines.append(f"estimator.fit({', '.join(['prepared, labels', *given])})")
        lines.append("from sklearn.pipeline import make_pipeline")
        lines.append(f"fitted = make_pipeline(prepare, {'chooser, ' if recipe.select else ''}estimator)")
        return lines

    def watched(self, counted: bool) -> list[str]:
        """What stops the estimator early."""
        recipe = self.recipe
        counts = f"held[{recipe.weight!r}].to_numpy()" if recipe.weight else "None"
        body = [
            *(["held = held.filter(pl.col(TARGET).is_in(known.tolist()))"] if self.classes else []),
            "others, truth = prepare.transform(inputs(held)), held[TARGET].to_numpy()",
            *(["others = chooser.transform(others)"] if recipe.select else []),
        ]
        imports = []
        if recipe.balance:
            imports = ["from sklearn.utils.class_weight import compute_sample_weight"]
            counts = 'compute_sample_weight("balanced", truth)' + (f" * {counts}" if recipe.weight else "")
        body.append(f"counts = {counts}")
        if self.classes and not counted:
            body.append("labels = np.searchsorted(known, labels)")
        if self.classes:
            body.append("truth = np.searchsorted(known, truth)")
        body.append(f"watched = watching(estimator, others, truth, counts, patience={recipe.early_stopping})")
        return [*imports, "watched = {}", "if held is not None:\n" + indent("\n".join(body), "    ")]

    def named(self, member: Member) -> list[str]:
        return [
            "from sklearn.ensemble import VotingClassifier",
            "from sklearn.frozen import FrozenEstimator",
            "# A blend of one gives the classes their names back.",
            f'named = VotingClassifier([({member.name!r}, FrozenEstimator(fitted))], voting="soft")',
            "return named.fit(inputs(rows), rows[TARGET].to_numpy())",
        ]
