"""Python transforms whose code stands in the flow."""

from textwrap import indent

import polars as pl
import pytest

from datenstrecke.core.documents import document_load
from datenstrecke.core.formatting import document_format
from datenstrecke.projects.tests.folders import Folder, flow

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


def found(code: str, more: str = "") -> list[tuple[str, str, int]]:
    transforms = written(code, more).split("transforms:\n")[1]
    project = flow("orders: {connection: files, path: orders.parquet}", "\n".join(
        line[2:] for line in transforms.splitlines()
    ))  # fmt: skip
    return [(item.field, item.message, item.line) for item in project.diagnostics]


def test_the_code_in_a_flow_is_built(folder: Folder) -> None:
    folder.write("flows/main.yaml", written(DOUBLE))
    checked = folder.check()
    assert checked.diagnostics == []
    assert checked.schemas["doubled"] == checked.schemas["orders"]
    assert folder.build()["double"] == "built"
    assert folder.frame("doubled").collect()["amount"].to_list() == [20.0, 40.0, 60.0, 80.0]


def test_only_a_change_of_meaning_rebuilds(folder: Folder) -> None:
    folder.write("steps/rates.py", "RATE = 2\n")
    code = DOUBLE.replace("import polars as pl\n", "import polars as pl\n\nfrom steps.rates import RATE\n").replace(
        "* 2", "* RATE"
    )
    folder.write("flows/main.yaml", written(code))
    assert folder.build()["double"] == "built"
    folder.replace("flows/main.yaml", "# Both the price and the tax.", "# Another comment.")
    assert not folder.plan().work
    folder.write("steps/rates.py", "RATE = 3\n")
    assert folder.plan().step("double").reason == "code changed"
    folder.write("steps/rates.py", "RATE = 2\n")
    folder.replace("flows/main.yaml", "* RATE", "* RATE * 5")
    assert folder.plan().step("double").reason == "code changed"
    assert folder.build()["double"] == "built"
    assert folder.frame("doubled").collect()["amount"].to_list() == [100.0, 200.0, 300.0, 400.0]


def test_the_last_function_with_hints_has_the_ports() -> None:
    assert found(DOUBLE) == []
    assert found(DOUBLE.replace("orders: pl.LazyFrame", "sales: pl.LazyFrame")) == [
        ("inputs.orders", "A python transform has no input orders. It takes: sales", 6),
        ("inputs", "The input sales is missing", 6),
    ]


@pytest.mark.parametrize(
    ("code", "field", "message", "line"),
    [
        ("import polars as pl\n\ndef f(orders:\n", "code.3", "'(' was never closed", 11),
        ("x = 1\nreturn x\n", "code.2", "'return' outside function", 10),
        ("def f(orders):\n    return orders\n", "code",
         "Write a function with type hints for its inputs and its result: pl.LazyFrame, pl.DataFrame or Model", 8),
    ],
)  # fmt: skip
def test_what_cannot_run_is_told_without_running_it(code: str, field: str, message: str, line: int) -> None:
    assert found(code)[0] == (field, message, line)


def test_a_function_that_fits_an_estimator_is_a_helper() -> None:
    fit = "\n\ndef fit(rows: pl.DataFrame, labels: pl.Series) -> BaseEstimator:\n    return Ridge().fit(rows, labels)\n"
    assert found(DOUBLE + fit) == []


def test_it_takes_code_or_a_function() -> None:
    assert [message for _, message, _ in found(DOUBLE, "    function: steps.a:double\n")] == [
        "Give one of code or function"
    ]
    both = flow("orders: {connection: files, path: a.csv}", "x: {type: python, inputs: {}, outputs: {data: y}}")
    assert [item.message for item in both.diagnostics] == ["Give one of code or function"]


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
def test_the_check_names_the_line_of_the_code(folder: Folder, old: str, new: str, message: str, field: str) -> None:
    code = DOUBLE.replace(old, new)
    other = "  keep: {type: query, inputs: {data: orders}, outputs: {data: kept}, ops: [{limit: 1}]}\n"
    folder.write("flows/main.yaml", written(code) + other)
    checked = folder.check()
    assert [(item.message.split(". Did you mean: ")[0], item.field) for item in checked.diagnostics] == [
        (message, field)
    ]
    # An error in the code of one transform leaves the others checked.
    assert "kept" in checked.schemas


def test_a_failing_function_fails_its_step(folder: Folder, caplog: pytest.LogCaptureFixture) -> None:
    code = DOUBLE.replace("LazyFrame", "DataFrame").replace('twice("amount")', 'twice("amount") / len(None)')
    folder.write("flows/main.yaml", written(code))
    assert folder.check().diagnostics == []
    assert folder.build()["double"] == "failed"
    assert 'return orders.with_columns(twice("amount") / len(None))' in caplog.text


def test_code_reads_parameters_and_the_context(folder: Folder) -> None:
    code = """\
import polars as pl
from datenstrecke import Context


def double(orders: pl.DataFrame, ctx: Context, *, least: float) -> pl.DataFrame:
    return orders.filter(pl.col("amount") >= least).with_columns(day=pl.lit(ctx.run_date))
"""
    folder.write("flows/main.yaml", written(code, "    params: {least: 30}\n"))
    assert folder.build()["double"] == "built"
    assert folder.frame("doubled").collect().height == 2


def test_a_model_of_a_class_in_the_code_can_be_loaded(folder: Folder) -> None:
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
    folder.write("flows/main.yaml", written(code).replace("{data: doubled}", "{model: doubled}"))
    assert folder.build()["double"] == "built"
    assert folder.project().kinds["doubled"] == "model"
    workspace = folder.workspace().under(folder.plan(["doubled"]).fingerprints())
    rows = workspace.model("doubled").predict(pl.DataFrame({"id": [1]}))
    assert rows["prediction"].to_list() == [pytest.approx(20.0)]


def test_code_survives_the_formatter() -> None:
    text = document_format(written(DOUBLE))
    assert document_format(text) == text
    assert document_load(text)["transforms"]["double"]["code"] == DOUBLE
