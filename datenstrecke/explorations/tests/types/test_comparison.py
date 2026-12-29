"""Two snapshots of a dataset, compared by their schema, their statistics and their rows."""

from datetime import date, datetime
from typing import Any

import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.explorations.types.comparison import changes_count
from datenstrecke.explorations.types.pair import Pair
from datenstrecke.projects.tests.folders import Folder

FLOW = """\
datasets:
  sales: {connection: files, path: sales.parquet}
  kept: {}
transforms:
  keep:
    type: filter
    inputs: {data: sales}
    outputs: {data: kept}
    where: "TRUE"
"""
SALES = {"id": [1, 2, 3, 4], "shop": ["Bonn", "Ulm", None, "Ulm"], "amount": [10.0, 20.0, 30.0, 40.0]}
LATER = {"id": [2, 3, 4, 5], "shop": ["Ulm", None, "Köln", "Bonn"], "amount": [20.0, 30.5, 40.0, 50.0]}


class Versions:
    """A dataset whose source changes between two builds."""

    def __init__(self, folder: Folder) -> None:
        self.folder = folder
        folder.write("flows/main.yaml", FLOW)

    def build(self, rows: dict[str, Any] | pl.DataFrame) -> str:
        pl.DataFrame(rows).write_parquet(self.folder.root / "data/sales.parquet")
        self.folder.build()
        return self.folder.local().current()["kept"]

    def ask(self, type: str, before: str, after: str, **values: Any) -> tuple[dict[str, Any], pl.DataFrame]:
        asked = {"type": type, "node": "kept", "before": before, "after": after, **values}
        found = BaseExploration.parse(asked).explore(self.folder.workspace())
        return found.values(), pl.DataFrame() if found.rows is None else found.rows

    def compare(self, old: Any, new: Any, **values: Any) -> dict[str, Any]:
        return self.ask("comparison", self.build(old), self.build(new), **values)[0]


@pytest.fixture
def versions(folder: Folder) -> Versions:
    return Versions(folder)


def differ(answer: dict[str, Any]) -> dict[str, int | None]:
    return {column["name"]: column["differ"] for column in answer["columns"]}


def test_rows_are_counted_by_their_key(versions):
    answer = versions.compare(SALES, LATER)
    # The id has another value in every row, so it is found without a hint.
    assert answer["rows"] == {"keys": ["id"], "both": 3, "added": 1, "removed": 1, "changed": 2}
    assert (answer["before"], answer["after"]) == (4, 4)
    assert differ(answer) == {"id": None, "shop": 1, "amount": 1}


def test_a_page_shows_the_rows_that_are_different(versions):
    old, new = versions.build(SALES), versions.build(LATER)
    answer, rows = versions.ask("differences", old, new, kind="changed")
    assert answer == {"keys": ["id"], "offset": 0}
    assert rows.to_dicts() == [
        {
            "id": 3, "shop": None, "amount": 30.5, "shop__before": None, "amount__before": 30.0,
            "__differs": ["amount"],
        },
        {
            "id": 4, "shop": "Köln", "amount": 40.0, "shop__before": "Ulm", "amount__before": 40.0,
            "__differs": ["shop"],
        },
    ]  # fmt: skip
    _, rows = versions.ask("differences", old, new, column="amount")
    assert rows["id"].to_list() == [3]
    # The column that was asked for stands beside the key.
    assert rows.columns[:2] == ["id", "amount"]
    assert versions.ask("differences", old, new, kind="added")[1].to_dicts() == [
        {"id": 5, "shop": "Bonn", "amount": 50.0}
    ]
    assert versions.ask("differences", old, new, kind="removed")[1].to_dicts() == [
        {"id": 1, "shop": "Bonn", "amount": 10.0}
    ]


def test_the_schema_and_the_statistics_need_no_key(versions):
    old = {"shop": ["Bonn", "Bonn"], "amount": [1, 1], "gone": [1, 1]}
    new = {"shop": ["Bonn", "Ulm", "Ulm"], "amount": [1.0, 1.0, 4.0], "come": [True, True, True]}
    answer = versions.compare(old, new)
    assert (answer["before"], answer["after"], answer["rows"]) == (2, 3, None)
    columns = {column["name"]: column for column in answer["columns"]}
    assert list(columns) == ["shop", "amount", "come", "gone"]
    assert (columns["amount"]["before"]["type"], columns["amount"]["after"]["type"]) == ("Int64", "Float64")
    assert (columns["amount"]["before"]["mean"], columns["amount"]["after"]["mean"]) == (1, 2)
    assert (columns["come"]["before"], columns["gone"]["after"]) == (None, None)


def test_numbers_may_differ_by_the_tolerance():
    old = pl.LazyFrame({"id": range(5), "x": [0.1 + 0.2, 1.0, float("nan"), float("inf"), None]})
    new = pl.LazyFrame({"id": range(5), "x": [0.3, 1.25, float("nan"), 7.0, 0.0]})
    # 0.1 + 0.2 is 0.30000000000000004, which is only noise. Infinity is far from everything, and null is no zero.
    assert changes_count(Pair(old, new, ["id"], tolerance=0))[1] == {"x": 3}
    assert changes_count(Pair(old, new, ["id"], tolerance=0.25))[1] == {"x": 2}


def test_whole_numbers_have_no_tolerance(versions):
    answer = versions.compare({"id": [1, 2], "n": [1, 2]}, {"id": [1, 2], "n": [1, 3]}, tolerance=5, keys=["id"])
    assert differ(answer)["n"] == 1


def test_a_column_with_another_type_is_compared_by_its_values(versions):
    old = {
        "id": ["1", "2"], "n": [1, 2], "day": [date(2026, 1, 1), date(2026, 1, 2)], "word": [7, 8], "tags": [[1], [2]],
    }  # fmt: skip
    new = {
        "id": [1, 2], "n": [1.0, 2.5], "day": [datetime(2026, 1, 1), datetime(2026, 1, 2, 5)], "word": ["7", "9"],
        "tags": ["a", "b"],
    }  # fmt: skip
    answer = versions.compare(old, new, keys=["id"])
    assert answer["rows"] == {"keys": ["id"], "both": 2, "added": 0, "removed": 0, "changed": 1}
    # A list and a text have nothing in common, so nothing is said about them.
    assert differ(answer) == {"id": None, "n": 1, "day": 1, "word": 1, "tags": None}


def test_lists_and_structs_are_compared_as_a_whole(versions):
    old = {"id": [1, 2, 3], "tags": [["a"], ["b"], None], "place": [{"x": 1}, {"x": 2}, None]}
    new = {"id": [1, 2, 3], "tags": [["a"], ["c"], None], "place": [{"x": 1}, {"x": 2}, {"x": None}]}
    assert differ(versions.compare(old, new)) == {"id": None, "tags": 1, "place": 1}


def test_a_missing_key_is_a_key_like_any_other(versions):
    old = {"id": [1, None], "n": [1, 2]}
    new = {"id": [None, 3], "n": [5, 6]}
    answer = versions.compare(old, new, keys=["id"])
    assert answer["rows"] == {"keys": ["id"], "both": 1, "added": 1, "removed": 1, "changed": 1}


@pytest.mark.parametrize(
    ("keys", "message"),
    [
        (["shop"], r"shop does not name a row: in \w+, 1 row has an earlier key"),
        (["shopp"], r"Column shopp not found\. Did you mean shop\?"),
        (["tags"], r"tags is of the type List\(Int64\), which cannot name a row"),
    ],
)
def test_a_key_has_to_name_each_row(versions, keys, message):
    rows = {"id": [1, 2, 3], "shop": ["Bonn", "Ulm", "Ulm"], "tags": [[1], [2], [3]]}
    with pytest.raises(DefinitionError, match=message):
        versions.compare(rows, {**rows, "id": [1, 2, 4]}, keys=keys)


def test_the_definition_says_what_names_a_row(versions):
    versions.folder.replace("flows/main.yaml", "kept: {}", "kept: {checks: [{unique: [shop, day]}]}")
    old = {"id": [1, 2, 3], "shop": ["a", "a", "b"], "day": [1, 2, 1], "amount": [1.0, 2.0, 3.0]}
    new = {"id": [7, 8, 9], "shop": ["a", "a", "b"], "day": [1, 2, 1], "amount": [1.0, 2.0, 4.0]}
    answer = versions.compare(old, new)
    assert answer["rows"] == {"keys": ["shop", "day"], "both": 3, "added": 0, "removed": 0, "changed": 3}


def test_a_measure_names_no_row(versions):
    assert versions.compare({"amount": [1.0, 2.0]}, {"amount": [1.0, 3.0]})["rows"] is None


def test_a_key_that_was_only_guessed_is_dropped(versions):
    """A check that only warns can fail, and then its columns do not name a row."""
    versions.folder.replace("flows/main.yaml", "kept: {}", "kept: {checks: [{unique: [shop], severity: warn}]}")
    assert versions.compare({"shop": ["a", "a"], "n": [1, 1]}, {"shop": ["a", "b"], "n": [1, 1]})["rows"] is None


def test_a_check_with_a_tolerance_names_no_row(versions):
    """It lets rows repeat, so another column has to name them."""
    check = "kept: {checks: [{unique: [shop], tolerance: {rows: 1}}]}"
    versions.folder.replace("flows/main.yaml", "kept: {}", check)
    assert versions.compare(SALES, LATER)["rows"]["keys"] == ["id"]


def test_large_tables_are_compared_part_by_part(versions, monkeypatch):
    old = pl.DataFrame({"id": range(1_000), "n": range(1_000)})
    new = old.with_columns(n=pl.when(pl.col("id") % 10 == 0).then(-1).otherwise("n")).filter(pl.col("id") >= 5)
    new = pl.concat([new, pl.DataFrame({"id": range(1_000, 1_007), "n": [0] * 7})])
    first, second = versions.build(old), versions.build(new)
    whole = versions.ask("comparison", first, second)[0]
    assert whole["rows"] == {"keys": ["id"], "both": 995, "added": 7, "removed": 5, "changed": 99}
    monkeypatch.setattr("datenstrecke.explorations.types.base_comparison.ROWS", 100)
    assert versions.ask("comparison", first, second)[0] == whole
    pages = [versions.ask("differences", first, second, offset=at, limit=40)[1] for at in (0, 40, 80, 120)]
    assert [page.height for page in pages] == [40, 40, 19, 0]
    assert sorted(pl.concat(pages)["id"]) == list(range(10, 1_000, 10))


def test_a_table_can_be_all_key(versions):
    old, new = versions.build({"id": [1, 2]}), versions.build({"id": [2, 3]})
    assert versions.ask("comparison", old, new)[0]["rows"]["changed"] == 0
    assert versions.ask("differences", old, new)[1].is_empty()


def test_differences_need_a_key_and_a_known_column(versions):
    old, new = versions.build(SALES), versions.build(LATER)
    with pytest.raises(DefinitionError, match="Name the columns that name a row"):
        versions.ask("differences", old, new, keys=[])
    with pytest.raises(DefinitionError, match=r"Column amont not found\. Did you mean amount\?"):
        versions.ask("differences", old, new, column="amont")


def test_an_older_snapshot_answers_every_question(versions):
    old = versions.build(SALES)
    versions.build(LATER)
    workspace = versions.folder.workspace()

    def total(**values: Any) -> list[int]:
        found = BaseExploration.parse({"type": "rows", "node": "kept", **values}).explore(workspace)
        assert found.rows is not None
        return found.rows["id"].to_list()

    assert total() == [2, 3, 4, 5]
    assert total(snapshot=old) == [1, 2, 3, 4]
    with pytest.raises(StepError, match="The snapshot 0123 of kept was deleted"):
        total(snapshot="0123")
    with pytest.raises(StepError, match="The snapshot 0123 of kept was deleted"):
        versions.ask("comparison", "0123", old)
