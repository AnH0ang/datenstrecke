"""The help of the expression editor in the Studio: each example has to give what the help says."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl
import pytest

HELP = Path(__file__).parents[3] / "apps/studio/src/widgets/node-form/model/functions.json"
ROWS = pl.LazyFrame({"amount": [10, 20, 60], "plan": ["basic", "pro", "pro"]})
EXAMPLES = [
    (group["title"], item["example"], item["result"])
    for group in json.loads(HELP.read_text())
    for item in group["functions"]
]


def shown(value: Any) -> str:
    match value:
        case None:
            return "null"
        case bool():
            return str(value).lower()
        case float() | Decimal():
            return f"{float(value):g}"
        case _:
            return str(value)


@pytest.mark.parametrize(("group", "example", "result"), EXAMPLES, ids=[example for _, example, _ in EXAMPLES])
def test_an_example_gives_what_the_help_says(group: str, example: str, result: str) -> None:
    found = [shown(value) for value in ROWS.sql(f"SELECT {example} AS x FROM self").collect()["x"]]
    # A window gives each row a value of its own.
    assert (", ".join(found) if group == "Windows" else found[0]) == result
