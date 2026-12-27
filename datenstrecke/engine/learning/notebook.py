"""The training code of a version as a marimo notebook, written from what the version records.

It fits the model in the same way as the engine. The parts that are longer than a line are the source of the engine
itself, so that both cannot drift apart. Nothing is imported or run to write it.
"""

import inspect
import json
from collections.abc import Callable
from textwrap import dedent, indent
from typing import Any

import polars as pl

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR
from datenstrecke.engine.learning.balance import oversample
from datenstrecke.engine.learning.calibration import calibrated_fit
from datenstrecke.engine.learning.dividing import divide_groups, divide_random, divide_time
from datenstrecke.engine.learning.ensemble import blend_fit, stack_fit
from datenstrecke.engine.learning.estimators import BOOSTERS, package_of
from datenstrecke.engine.learning.features import RARE
from datenstrecke.engine.learning.fitting import COUNTED, columns_of
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.preparation import preparation_build
from datenstrecke.engine.learning.recipe import Member, Recipe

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
    return rows.select(pl.col(NUMERIC).cast(pl.Float64), pl.col(TEXT).cast(pl.String))
'''


def cell(body: str, *, reads: str = "", gives: str = "", hidden: bool = False) -> str:
    """A cell with the names that it takes from other cells and the ones that it gives to them."""
    head = "@app.cell(hide_code=True)" if hidden else "@app.cell"
    result = f"return ({gives},)" if gives else "return"
    return f"{head}\ndef _({reads}):\n{indent(body.strip(), '    ')}\n    {result}\n"


def function(source: str | Callable[..., Any]) -> str:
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
    numeric, text = columns_of(recipe, schema)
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
    train = "model = ds.Model(estimator=fit(rows), features=NUMERIC + TEXT, target=TARGET)\nmodel.predict(rows)"
    measure = f"""\
# On rows that the model did not learn from.
measured = [
    ds.Model(estimator=fit(rest), features=NUMERIC + TEXT, target=TARGET).measure(held)
    for rest, held in divide(rows, {ways(recipe)})
]
pl.DataFrame(measured)"""
    functions = "\n\n".join(function(part) for part in functions_of(recipe, manifest.task, own=own))
    names = {"TARGET": recipe.target, "NUMERIC": numeric, "TEXT": text}
    setup = [
        *(["from collections.abc import Callable[..., Any]"] if "Callable[..., Any]" in functions else []),
        "from typing import Any",
        "",
        "import marimo as mo",
        *(["import numpy as np"] if "    labels = np.unique" in functions else []),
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


def functions_of(recipe: Recipe, task: str, *, own: bool) -> list[str | Callable[..., Any]]:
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
    parts: list[str | Callable[..., Any]] = [way, divide]
    if not own:
        parts.append(preparation_build)
    if recipe.balance in ("oversample", "smote"):
        parts.append(oversample)
    whole = "fit_plain" if recipe.calibrate else "fit"
    if recipe.ensemble:
        parts += [member_write(f"fit_{member.name}", member, recipe, task) for member in recipe.members]
        fits = ", ".join(f"{member.name!r}: fit_{member.name}" for member in recipe.members)
        given = "rows, inputs=inputs, target=TARGET"
        if recipe.ensemble == "stack":
            given += f", parts=divide(rows, None, {rule.folded(5).folds})"
        parts.append(stack_fit if recipe.ensemble == "stack" else blend_fit)
        parts.append(
            f"def {whole}(rows: pl.DataFrame) -> Any:\n    return {recipe.ensemble}_fit({{{fits}}}, {given})\n"
        )
    else:
        parts.append(member_write(whole, recipe.members[0], recipe, task))
    if recipe.calibrate:
        given = f"inputs=inputs, target=TARGET, part=part, method={recipe.calibrate!r}"
        body = f"[part] = divide(rows, {rule.once().holdout}, None)\nreturn calibrated_fit(fit_plain, rows, {given})"
        parts += [calibrated_fit, f"def fit(rows: pl.DataFrame) -> Any:\n{indent(body, '    ')}\n"]
    return parts


def member_write(name: str, member: Member, recipe: Recipe, task: str) -> str:
    """The function that fits one estimator: what `member_fit` does, without what this member does not need."""
    if ":" in member.estimator:
        arguments = "".join(f", {key}={value!r}" for key, value in member.params.items())
        body = f"return {member.estimator.split(':')[1]}(inputs(rows), rows[TARGET]{arguments})"
        return f"def {name}(rows: pl.DataFrame) -> Any:\n    {body}\n"
    algorithm = BY_ESTIMATOR.get(member.estimator)
    scaled, graded = bool(algorithm and algorithm.scaled), algorithm is None or algorithm.graded
    params = {key: repr(value) for key, value in {**member.fixed, **member.params}.items()}
    lines = [
        f"prepare = preparation_build(NUMERIC, TEXT, scaled={scaled}, rare={RARE})",
        "table = prepare.fit_transform(inputs(rows))",
        "labels = rows[TARGET].to_numpy()",
    ]
    if recipe.weight:
        lines.append(f"weights = rows[{recipe.weight!r}].to_numpy()")
    if recipe.balance == "weights":
        lines.append("from sklearn.utils.class_weight import compute_sample_weight\n")
        factor = " * weights" if recipe.weight else ""
        lines.append(f'weights = compute_sample_weight("balanced", labels){factor}')
    elif recipe.balance:
        given = f"{'weights' if recipe.weight else None}, smote={recipe.balance == 'smote'}, seed={recipe.seed}"
        lines.append(f"table, labels, weights = oversample(table, labels, {given})")
    if recipe.monotonic:
        signs = {key: 1 if way == "increasing" else -1 for key, way in recipe.monotonic.items()}
        lines.append(f"signs = {json.dumps(signs, ensure_ascii=False)}")
        lines.append("constraints = [signs.get(column, 0) for column in prepare.get_feature_names_out()]")
        key = "monotone_constraints" if package_of(member.estimator) in BOOSTERS else "monotonic_cst"
        params[key] = "tuple(constraints)" if package_of(member.estimator) == "xgboost" else "constraints"
    counted = task == "classification" and package_of(member.estimator) in COUNTED
    if counted:
        lines.append("labels = np.unique(labels, return_inverse=True)[1]")
    lines.append(f"estimator = {call(member.estimator.split('.')[-1], params)}")
    if not graded:
        lines.append("from sklearn.calibration import CalibratedClassifierCV\n")
        lines.append("estimator = CalibratedClassifierCV(estimator, ensemble=False)")
    weighed = recipe.weight or recipe.balance == "weights"
    lines.append(f"estimator.fit(table, labels{', sample_weight=weights' if weighed else ''})")
    lines.append("from sklearn.pipeline import make_pipeline\n")
    lines.append("fitted = make_pipeline(prepare, estimator)")
    if counted:
        lines.append(
            dedent(f"""\
            # A blend of one gives the classes their names back.
            from sklearn.ensemble import VotingClassifier
            from sklearn.frozen import FrozenEstimator

            named = VotingClassifier([({member.name!r}, FrozenEstimator(fitted))], voting="soft")
            return named.fit(inputs(rows), rows[TARGET].to_numpy())""")
        )
    else:
        lines.append("return fitted")
    # The imports of a function stand at its top.
    whole = "\n".join(lines).split("\n")
    imports = sorted({line for line in whole if line.startswith("from ")})
    rest = [line for line in whole if line and not line.startswith("from ")]
    return f"def {name}(rows: pl.DataFrame) -> Any:\n{indent('\n'.join([*imports, '', *rest]), '    ')}\n"
