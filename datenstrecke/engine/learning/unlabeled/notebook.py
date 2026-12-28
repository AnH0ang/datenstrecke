"""The training code of a version that learned without a target. It fits the model in the same way as the engine."""

import polars as pl

from datenstrecke.engine.code import Code
from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.learning import encoders
from datenstrecke.engine.learning.cells import book_write, call, cell, define, function
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.preparation import MODULES, Preparer, Written
from datenstrecke.engine.learning.recipe import Recipe
from datenstrecke.engine.learning.unlabeled.clusterers import CLUSTERERS
from datenstrecke.engine.learning.unlabeled.sorting import clusters_sort

MEASURE = """\
# From -1 to 1. Near 1, the rows are much closer to their own cluster than to the next one.
prepare, estimator = model.estimator
some = prepare.transform(inputs(rows.sample(min(rows.height, 5_000), seed=0)))
silhouette_score(some, estimator.predict(some))"""


def unlabeled_write(name: str, manifest: ModelManifest, recipe: Recipe) -> str:
    grouped = manifest.task == "clustering"
    schema = pl.Schema({column: type_parse(text) for column, text in manifest.schema_.items()})
    module, estimator = recipe.members[0].estimator.rsplit(".", 1)
    fit, used = fit_write(recipe, schema, grouped=grouped)
    functions = [*(getattr(encoders, item) for item in sorted(used) if hasattr(encoders, item)), fit]
    named = ", names=NAMES" if grouped else ""
    cells = [
        cell(f'rows = ds.dataset("{manifest.trained_on.partition("@")[0]}").collect()\nrows', gives="rows"),
        cell(
            f"model = ds.Model(estimator=fit(rows), features=FEATURES{named})\nmodel.predict(rows)",
            reads="rows",
            gives="model",
        ),
        *([cell(MEASURE, reads="model, rows")] if grouped else []),
    ]
    return book_write(
        name,
        manifest,
        imports=[
            f"from {module} import {estimator}",
            *(["from sklearn.metrics import silhouette_score"] if grouped else []),
        ],
        names={"FEATURES": recipe.features, **({"NAMES": manifest.classes} if grouped else {})},
        functions="\n\n".join(map(function, [clusters_sort, *functions] if grouped else functions)),
        cells=cells,
    )


def fit_write(recipe: Recipe, schema: pl.Schema, *, grouped: bool) -> tuple[str, set[str]]:
    """The function `fit`, and the names that its preparation is made of."""
    [member], tools = recipe.members, Written()
    preparer = Preparer(tools, Code("table"), package="sklearn", scaled=grouped, classes=False, seed=recipe.seed)
    steps = "".join(f"        {step!r},\n" for step in preparer.steps(recipe.columns(schema)))
    params = {key: repr(value) for key, value in {**member.fixed, **member.params}.items()}
    lines = [
        "from sklearn.compose import ColumnTransformer",
        "from sklearn.pipeline import make_pipeline",
        *(f"from {MODULES[name]} import {name}" for name in tools.used if "sklearn" in MODULES[name]),
        "table = inputs(rows)",
        f"prepare = ColumnTransformer(\n    [\n{steps}    ],\n    verbose_feature_names_out=False,\n)",
        "prepared = prepare.fit_transform(table)",
        f"estimator = {call(member.estimator.split('.')[-1], params)}",
        "estimator.fit(prepared)",
    ]
    if grouped:
        [least] = [item.least for item in CLUSTERERS.values() if item.estimator == member.estimator]
        lines.append(f"clusters_sort(estimator, prepared, {least})")
    lines.append("return make_pipeline(prepare, estimator)")
    return define("fit", "rows: pl.DataFrame", lines), tools.used
