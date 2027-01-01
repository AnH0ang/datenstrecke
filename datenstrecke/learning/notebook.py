"""The training code of a version as a marimo notebook, written from what the version records.

It fits the model in the same way as the engine. The parts that are longer than a line are the source of the engine
itself, so that both cannot drift apart. Nothing is imported or run to write it.
"""

from collections.abc import Callable
from textwrap import indent

import polars as pl

from datenstrecke.core.dtypes import type_parse
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.learning import encoders
from datenstrecke.learning.balance import oversample
from datenstrecke.learning.calibration import calibrated_fit
from datenstrecke.learning.cells import book_write, cell, function
from datenstrecke.learning.dividing import divide_groups, divide_random, divide_time
from datenstrecke.learning.ensemble import blend_fit, stack_fit
from datenstrecke.learning.fitting import stops_early
from datenstrecke.learning.forecasting.notebook import forecasting_write
from datenstrecke.learning.member_writer import MemberWriter
from datenstrecke.learning.model import ModelManifest
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.learning.selection import columns_choose
from datenstrecke.learning.stopping import trees_best, watching
from datenstrecke.learning.unlabeled.notebook import unlabeled_write


def notebook_write(name: str, manifest: ModelManifest) -> str:
    """The notebook of a version of the model `name`."""
    recipe = manifest.recipe
    if recipe is None:
        raise DefinitionError(f"{name} comes from a python transform, or from a version before notebooks were written")
    if manifest.timeline:
        return forecasting_write(name, manifest, recipe)
    if not recipe.target:
        return unlabeled_write(name, manifest, recipe)
    own = ":" in recipe.members[0].estimator
    schema = pl.Schema({column: type_parse(text) for column, text in manifest.schema_.items()})
    imports = sorted({import_of(member, own=own) for member in recipe.members})
    if own:
        # The functions of the project are found from its folder, which is the one above the notebooks.
        imports = ["import sys", "", "sys.path.insert(0, str(mo.notebook_dir().parent))", *imports]
    dataset, _ = manifest.learned_from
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
    cells = [
        cell(load, gives="rows"),
        cell(train, reads="rows", gives="model"),
        cell(measure, reads="rows"),
    ]
    names = {"TARGET": recipe.target, "FEATURES": recipe.features}
    return book_write(name, manifest, imports=imports, names=names, functions=functions, cells=cells)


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
