"""The training code of a version that says how series go on.

A forecast is made of many small steps before an estimator sees a number, so the notebook calls the engine for them.
What decides the model stands in the notebook, and can be changed there.
"""

from pprint import pformat
from textwrap import indent

from datenstrecke.engine.learning.cells import book_write, cell, define
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.recipe import Recipe

AGAIN = """\
# The last horizon, forecast from what was known before it.
panel = training.panel
[answers] = training.answer(recipe, [panel.origin - panel.timeline.ahead])
pl.DataFrame([metrics_measure(answers)])"""


def forecasting_write(name: str, manifest: ModelManifest, recipe: Recipe) -> str:
    assert manifest.timeline
    timeline = manifest.timeline.model_dump(exclude_defaults=True, exclude={"until"})
    members = [member.model_dump(exclude_defaults=True) for member in recipe.members]
    given = {**recipe.model_dump(include={"target", "features", "ensemble"}), "members": members}
    begin = [
        f"timeline = Timeline(\n{written(timeline)})",
        "rows = rows.select(*timeline.needed, timeline.target)",
        "schema = {name: str(rows.schema[name]) for name in timeline.needed}",
        f"return Training(panel_build(timeline, rows), schema, seed={recipe.seed})",
    ]
    dataset = manifest.trained_on.partition("@")[0]
    return book_write(
        name,
        manifest,
        imports=[
            "from datenstrecke.engine.learning.forecasting.panel import panel_build",
            "from datenstrecke.engine.learning.forecasting.timeline import Timeline",
            "from datenstrecke.engine.learning.forecasting.training import Training",
            "from datenstrecke.engine.learning.metrics import metrics_measure",
            "from datenstrecke.engine.learning.recipe import Recipe",
        ],
        names={},
        functions="@app.function\n" + define("begin", "rows: pl.DataFrame", begin),
        cells=[
            cell(f'rows = ds.dataset("{dataset}").collect()\nrows', gives="rows"),
            cell(
                f"training = begin(rows)\nrecipe = Recipe(\n{written(given)})\n"
                "model = training.fit(recipe, training.panel.origin)\nmodel.forecast(rows)",
                reads="rows",
                gives="model, recipe, training",
            ),
            cell(AGAIN, reads="recipe, training"),
        ],
        prepared=False,
    )


def written(arguments: dict) -> str:
    """Arguments with their values, one per line."""
    return "".join(
        indent(f"{name}={pformat(value, width=100, sort_dicts=False)},\n", "    ") for name, value in arguments.items()
    )
