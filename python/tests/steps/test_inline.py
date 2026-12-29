"""Python transforms whose code stands in the flow."""

from textwrap import indent

import polars as pl
import pytest

from tests.conftest import Folder

HEAD = """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  double:
    type: python
    inputs: {orders: orders}
    outputs: {data: doubled}
"""
DOUBLE = """\
import polars as pl


def twice(column: str) -> pl.Expr:
    return pl.col(column) * 2


def double(orders: pl.LazyFrame) -> pl.LazyFrame:
    # Both the price and the tax.
    return orders.with_columns(twice("amount"))
"""


def written(code: str, more: str = "") -> str:
    return f"{HEAD}{more}    code: |\n{indent(code, '      ')}"


def test_the_code_in_a_flow_is_built(shop: Folder) -> None:
    shop.write("flows/main.yaml", written(DOUBLE))
    checked = shop.check()
    assert checked["diagnostics"] == []
    assert checked["schemas"]["doubled"] == checked["schemas"]["orders"]
    assert shop.statuses()["double"] == "built"
    assert shop.frame("doubled")["amount"].to_list() == [20.0, 40.0, 60.0, 80.0]


def test_only_a_change_of_meaning_rebuilds(shop: Folder) -> None:
    shop.write("steps/rates.py", "RATE = 2\n")
    code = DOUBLE.replace("import polars as pl\n", "import polars as pl\n\nfrom steps.rates import RATE\n")
    shop.write("flows/main.yaml", written(code.replace("* 2", "* RATE")))
    assert shop.statuses()["double"] == "built"
    shop.replace("flows/main.yaml", "# Both the price and the tax.", "# Another comment.")
    assert shop.reasons()["double"][0] == "reuse"
    shop.write("steps/rates.py", "RATE = 3\n")
    assert shop.reasons()["double"] == ("build", "code changed")
    shop.write("steps/rates.py", "RATE = 2\n")
    shop.replace("flows/main.yaml", "* RATE", "* RATE * 5")
    assert shop.reasons()["double"] == ("build", "code changed")
    assert shop.statuses()["double"] == "built"
    assert shop.frame("doubled")["amount"].to_list() == [100.0, 200.0, 300.0, 400.0]


def test_the_last_function_with_hints_has_the_ports(shop: Folder) -> None:
    shop.write("flows/main.yaml", written(DOUBLE.replace("orders: pl.LazyFrame", "sales: pl.LazyFrame")))
    assert shop.problems() == [
        ("inputs.orders", "A python transform has no input orders. It takes: sales"),
        ("inputs", "The input sales is missing"),
    ]


@pytest.mark.parametrize(
    ("code", "field", "line"),
    [
        ("import polars as pl\n\nx = = 1\n", "code.3", 11),
        ("def f(orders):\n    return orders\n", "code", 8),
        # Only Python itself finds this one.
        (DOUBLE + "\nreturn 3\n", "code.12", 20),
        ("x = 1\ndef f(orders:\n", "code.2", 10),
    ],
)
def test_what_cannot_run_is_told_with_its_line(shop: Folder, code: str, field: str, line: int) -> None:
    shop.write("flows/main.yaml", written(code))
    found = shop.check()["diagnostics"][0]
    assert (found["field"], found["line"]) == (field, line)


def test_a_function_that_fits_an_estimator_is_a_helper(shop: Folder) -> None:
    fit = "\n\ndef fit(rows: pl.DataFrame, labels: pl.Series) -> 'BaseEstimator':\n    return None\n"
    shop.write("flows/main.yaml", written(DOUBLE + fit))
    assert shop.problems() == []


def test_it_takes_code_or_a_function(shop: Folder) -> None:
    shop.write("flows/main.yaml", written(DOUBLE, "    function: steps.a:double\n"))
    assert ("code", "Give one of code or function") in shop.problems()
    shop.write("flows/main.yaml", HEAD)
    assert ("code", "Give one of code or function") in shop.problems()


MISSPELLED = "AttributeError: 'LazyFrame' object has no attribute 'with_colums'"


@pytest.mark.parametrize(
    ("old", "new", "message", "field"),
    [
        ('twice("amount")', 'twise("amount")', "NameError: name 'twise' is not defined", "code.10"),
        ("orders.with_columns", "orders.with_colums", MISSPELLED, "code.10"),
        ("pl.col(column) * 2", "1 / 0", "ZeroDivisionError: division by zero", "code.5"),
        ("import polars as pl", "import nowhere", "ModuleNotFoundError: No module named 'nowhere'", "code.1"),
        ('twice("amount")', 'twice("amuont")', "Column amuont not found. Did you mean amount?", "code"),
    ],
)
def test_the_check_names_the_line_of_the_code(shop: Folder, old: str, new: str, message: str, field: str) -> None:
    other = "  keep: {type: query, inputs: {data: orders}, outputs: {data: kept}, ops: [{limit: 1}]}\n"
    shop.write("flows/main.yaml", written(DOUBLE.replace(old, new)) + other)
    checked = shop.check()
    [found] = checked["diagnostics"]
    assert (found["message"].split(". Did you mean: ")[0], found["field"]) == (message, field)
    # An error in the code of one transform leaves the others checked.
    assert "kept" in checked["schemas"]


def test_a_failing_function_fails_its_step(shop: Folder) -> None:
    code = DOUBLE.replace("LazyFrame", "DataFrame").replace('twice("amount")', 'twice("amount") / len(None)')
    shop.write("flows/main.yaml", written(code))
    assert shop.problems() == []
    result = shop.build()["double"]
    assert result["status"] == "failed"
    assert result["error"] == "TypeError: object of type 'NoneType' has no len()"


def test_code_reads_parameters_and_the_context(shop: Folder) -> None:
    code = """\
import polars as pl
from datenstrecke import Context


def double(orders: pl.DataFrame, ctx: Context, *, least: float) -> pl.DataFrame:
    return orders.filter(pl.col("amount") >= least).with_columns(day=pl.lit(ctx.run_date))
"""
    shop.write("flows/main.yaml", written(code, "    params: {least: 30}\n"))
    assert shop.statuses()["double"] == "built"
    rows = shop.frame("doubled")
    assert (rows.height, rows.schema["day"]) == (2, pl.Date)


def test_a_model_of_a_class_in_the_code_can_be_loaded(lab: Folder) -> None:
    code = """\
import polars as pl
from datenstrecke import Model
from sklearn.linear_model import LinearRegression


class Doubling(LinearRegression):
    def predict(self, rows):
        return super().predict(rows) * 2


def fit(orders: pl.DataFrame) -> Model:
    return Model(estimator=Doubling().fit(orders.select("id"), orders["amount"]), features=["id"], target="amount")
"""
    lab.write("flows/main.yaml", written(code).replace("{data: doubled}", "{model: doubled}"))
    assert lab.statuses()["double"] == "built"
    assert lab.manifest("doubled")["kind"] == "model"
    rows = lab.model("doubled").predict(pl.DataFrame({"id": [1]}))
    assert rows["prediction"].to_list() == [pytest.approx(20.0)]
