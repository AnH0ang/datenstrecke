"""Nobody who edits a flow can read or write the files of a worker with SQL."""

from pathlib import Path

import polars as pl
import pytest
from polars.exceptions import PolarsError

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.sql import expression_check, self_run, sql_run

FRAME = pl.LazyFrame({"a": [1, 2, 3], "note": ["v1.2", "v1.3", None]})


@pytest.fixture
def secret(tmp_path: Path) -> Path:
    path = tmp_path / "secret.csv"
    path.write_text("a\n3\n")
    return path


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM '{path}'",
        "/* x */ SELECT * FROM read_csv('{path}')",
        "SELECT * FROM t WHERE a IN (FROM '{path}')",
        "COPY t TO '{path}.out'",
        "/* /* */ SELECT */ COPY t TO '{path}.out'",
    ],
)
def test_a_statement_touches_no_files(secret: Path, query: str) -> None:
    with pytest.raises(DefinitionError, match="and no files"):
        sql_run(query.replace("{path}", str(secret)), {"t": FRAME}).collect()
    assert [path.name for path in secret.parent.iterdir()] == ["secret.csv"]


@pytest.mark.parametrize("name", ["secret.csv", "missing.csv"])
@pytest.mark.parametrize(
    "expression",
    [
        "a = (SELECT MAX(a) FROM read_csv('{path}'))",
        "a IN (FROM '{path}')",
        "a IN (SELECT nope FROM '{path}')",
        # It ends our SELECT early, and puts a table of its own after it.
        "a) AS x FROM read_csv('{path}') --",
    ],
)
def test_an_expression_reads_no_files(secret: Path, name: str, expression: str) -> None:
    text = expression.replace("{path}", str(secret.with_name(name)))
    with pytest.raises(DefinitionError, match="and no files"):
        self_run(FRAME, f"SELECT *, ({text}) AS x FROM self")


def test_an_expression_for_polars_opens_no_files(secret: Path) -> None:
    with pytest.raises(DefinitionError, match="and no files"):
        expression_check(f"a > (SELECT MAX(a) FROM '{secret}')")
    assert expression_check("EXTRACT(YEAR FROM day) = 2026 AND note LIKE '%.com'")


def test_an_expression_can_ask_about_its_own_table() -> None:
    assert self_run(FRAME, "SELECT a FROM self WHERE a > (SELECT AVG(a) FROM self)").collect().height == 1


def test_a_text_with_a_dot_does_not_hide_what_is_wrong() -> None:
    with pytest.raises(PolarsError, match="nope"):
        sql_run("SELECT a FROM t WHERE note = 'v1.2' AND nope = 1", {"t": FRAME})
    assert sql_run("SELECT a FROM t WHERE note = 'v1.2'", {"t": FRAME}).collect().item() == 1


FLOW = """\
datasets:
  t: {connection: files, path: orders.parquet}
  kept: {checks: [{expr: "CHECK"}]}
transforms:
  keep:
    type: query
    inputs: {data: t}
    outputs: {data: kept}
    ops:
      - filter: FILTER
  count:
    type: sql
    inputs: {t: t}
    outputs: {data: counted}
    query: "QUERY"
"""


@pytest.mark.parametrize("place", ["CHECK", "FILTER", "QUERY"])
def test_the_check_of_a_flow_finds_it(shop, secret: Path, place: str) -> None:
    fine = {"CHECK": "id > 0", "FILTER": "id > 0", "QUERY": "SELECT COUNT(*) AS n FROM t"}
    read = f"SELECT MAX(a) FROM read_csv('{secret}')"
    text = FLOW
    for name, value in (fine | {place: read if place == "QUERY" else f"id = ({read})"}).items():
        text = text.replace(name, value)
    shop.write("flows/main.yaml", text)
    assert ["no files" in item.message for item in shop.check().diagnostics] == [True]
