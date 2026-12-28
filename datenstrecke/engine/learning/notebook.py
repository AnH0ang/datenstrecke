"""The training code of a version as a marimo notebook, written from what the version records.

It fits the model in the same way as the engine. The parts that are longer than a line are the source of the engine
itself, so that both cannot drift apart. Nothing is imported or run to write it.
"""

import inspect
import json
from collections.abc import Callable
from textwrap import indent
from typing import Any

import polars as pl

from datenstrecke.engine.code import Code
from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning import encoders
from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR
from datenstrecke.engine.learning.balance import oversample
from datenstrecke.engine.learning.calibration import calibrated_fit
from datenstrecke.engine.learning.columns import Column, matrix
from datenstrecke.engine.learning.dividing import divide_groups, divide_random, divide_time
from datenstrecke.engine.learning.ensemble import blend_fit, stack_fit
from datenstrecke.engine.learning.estimators import BOOSTERS, package_of
from datenstrecke.engine.learning.fitting import COUNTED, stops_early
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.natives import natives_of
from datenstrecke.engine.learning.preparation import MODULES, Preparer, Written
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.selection import columns_choose
from datenstrecke.engine.learning.stopping import limited, trees_best, watching

START = """\
import marimo

app = marimo.App(width="medium")

"""
END = """\
if __name__ == "__main__":
    app.run()
"""
INPUTS = '''\
def inputs(rows: pl.DataFrame) -> pl.DataFrame:
    """The feature columns in the types that the model learns from."""
    return matrix(rows, FEATURES)
'''


def cell(body: str, *, reads: str = "", gives: str = "", hidden: bool = False) -> str:
    """A cell with the names that it takes from other cells and the ones that it gives to them."""
    head = "@app.cell(hide_code=True)" if hidden else "@app.cell"
    result = f"return ({gives},)" if gives else "return"
    return f"{head}\ndef _({reads}):\n{indent(body.strip(), '    ')}\n    {result}\n"


def function(source: str | Callable) -> str:
    return "@app.function\n" + (source if isinstance(source, str) else inspect.getsource(source))


def call(name: str, arguments: dict[str, Any]) -> str:
    """A call with one argument per line."""
    lines = "".join(f"    {key}={value},\n" for key, value in arguments.items())
    return f"{name}(\n{lines})" if arguments else f"{name}()"


def notebook_write(name: str, manifest: ModelManifest) -> str:
    """The notebook of a version of the model `name`."""
    recipe = manifest.recipe
    if recipe is None:
        raise DefinitionError(f"{name} comes from a python transform, or from a version before notebooks were written")
    own = ":" in recipe.members[0].estimator
    schema = pl.Schema({column: type_parse(text) for column, text in manifest.schema_.items()})
    imports = sorted({import_of(member, own=own) for member in recipe.members})
    if own:
        # The functions of the project are found from its folder, which is the one above the notebooks.
        imports = ["import sys", "", "sys.path.insert(0, str(mo.notebook_dir().parent))", *imports]
    dataset, _, fingerprint = manifest.trained_on.partition("@")
    intro = f'''\
mo.md("""
# {name}, version {manifest.version}

How this version was trained. It learned from the snapshot `{fingerprint}` of `{dataset}`.
This notebook reads the current snapshot, so it gives another model once the rows have changed.
""")'''
    load = f'rows = ds.dataset("{dataset}").filter(pl.col(TARGET).is_not_null()).collect()\nrows'
    train = "model = ds.Model(estimator=fit(rows), features=FEATURES, target=TARGET)\nmodel.predict(rows)"
    measure = f"""\
# On rows that the model did not learn from.
measured = [
    ds.Model(estimator=fit(rest), features=FEATURES, target=TARGET).measure(held)
    for rest, held in divide(rows, {ways(recipe)})
]
pl.DataFrame(measured)"""
    functions = "\n\n".join(map(function, functions_of(recipe, manifest.task, schema, own=own)))
    names = {"TARGET": recipe.target, "FEATURES": recipe.features}
    setup = [
        *(["from collections.abc import Callable"] if "Callable" in functions else []),
        "from typing import Any",
        "",
        "import marimo as mo",
        *(["import numpy as np"] if "    known = np.unique" in functions else []),
        "import polars as pl",
        *imports,
        "",
        "import datenstrecke as ds",
        "",
        # A text in JSON is one in Python, too, and in the usual quotes.
        *(f"{name} = {json.dumps(value, ensure_ascii=False)}" for name, value in names.items()),
    ]
    parts = [
        "with app.setup:\n" + indent("\n".join(setup), "    ") + "\n",
        cell(intro, hidden=True),
        function(matrix),
        function(INPUTS),
        functions,
        cell(load, gives="rows"),
        cell(train, reads="rows", gives="model"),
        cell(measure, reads="rows"),
    ]
    return START + "\n\n".join(parts) + "\n\n" + END


def import_of(member: Member, *, own: bool) -> str:
    module, name = member.estimator.split(":") if own else member.estimator.rsplit(".", 1)
    return f"from {module} import {name}"


def ways(recipe: Recipe) -> str:
    """The arguments that say how rows are held out."""
    return f"holdout={recipe.validation.holdout}, folds={recipe.validation.folds}"


def functions_of(recipe: Recipe, task: str, schema: pl.Schema, *, own: bool) -> list[str | Callable]:
    """The functions of the notebook. The last ones are `divide` and `fit`."""
    rule, classes = recipe.validation, task == "classification"
    seeded = f"holdout=holdout, folds=folds, classes={classes}, seed={recipe.seed}"
    if rule.order:
        way, found = divide_time, f"divide_time(rows[{rule.order!r}], holdout=holdout, folds=folds)"
    elif rule.by:
        keys = f"rows.select(pl.struct({rule.by!r}).rank('dense')).to_series().to_numpy()"
        way, found = divide_groups, f"divide_groups({keys}, rows[TARGET].to_numpy(), {seeded})"
    else:
        way, found = divide_random, f"divide_random(rows[TARGET].to_numpy(), {seeded})"
    divide = f'''\
def divide(rows: pl.DataFrame, holdout: float | None, folds: int | None) -> list[Any]:
    """Rows to learn from and rows to measure on."""
    found = {found}
    return [(rows[rest], rows[held]) for rest, held in found]
'''
    columns = [] if own else recipe.columns(schema)
    writer = MemberWriter(recipe, task, columns)
    whole = "fit_plain" if recipe.calibrate else "fit"
    fits = {member.name: f"fit_{member.name}" if recipe.ensemble else whole for member in recipe.members}
    written = [part for member in recipe.members for part in writer.write(fits[member.name], member)]
    parts: list[str | Callable] = [way, divide]
    parts += [getattr(encoders, name) for name in sorted(writer.used) if hasattr(encoders, name)]
    if recipe.select:
        parts.append(columns_choose)
    if recipe.balance in ("oversample", "smote"):
        parts.append(oversample)
    if any(stops_early(member, recipe) for member in recipe.members):
        parts += [watching, trees_best]
    parts += written
    if recipe.ensemble:
        listed = ", ".join(f"{member!r}: {name}" for member, name in fits.items())
        given = "rows, inputs=inputs, target=TARGET"
        if recipe.ensemble == "stack":
            given += f", parts=divide(rows, None, {rule.folded(5).folds})"
        parts.append(stack_fit if recipe.ensemble == "stack" else blend_fit)
        parts.append(
            f"def {whole}(rows: pl.DataFrame) -> Any:\n    return {recipe.ensemble}_fit({{{listed}}}, {given})\n"
        )
    if recipe.calibrate:
        given = f"inputs=inputs, target=TARGET, part=part, method={recipe.calibrate!r}"
        body = f"[part] = divide(rows, {rule.once().holdout}, None)\nreturn calibrated_fit(fit_plain, rows, {given})"
        parts += [calibrated_fit, f"def fit(rows: pl.DataFrame) -> Any:\n{indent(body, '    ')}\n"]
    return parts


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


def define(name: str, arguments: str, lines: list[str]) -> str:
    """A function whose imports stand at its top."""
    modules: dict[str, set[str]] = {}
    for line in lines:
        if line.startswith("from "):
            module, found = line.removeprefix("from ").split(" import ")
            modules.setdefault(module, set()).add(found)
    imports = [f"from {module} import {', '.join(sorted(found))}" for module, found in sorted(modules.items())]
    rest = [line for line in lines if not line.startswith("from ")]
    body = indent("\n".join([*imports, *([""] if imports else []), *rest]), "    ")
    return f"def {name}({arguments}) -> Any:\n{body}\n"
