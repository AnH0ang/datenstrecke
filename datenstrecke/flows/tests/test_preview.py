"""Which rows a preview reads, and what is told about their columns."""

from datetime import datetime

import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.flows.preview import preview_read
from datenstrecke.flows.profile import profile_read
from datenstrecke.flows.sample import Sample
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.runs.payload import PreviewRequest

FLOW = """\
datasets:
  events: {connection: files, path: events.parquet}
  customers: {connection: files, path: customers.parquet}
transforms:
  label:
    type: query
    inputs: {data: events, customers: customers}
    outputs: {data: labelled}
    ops:
      - join: {with: customers, on: [customer], how: left}
"""


@pytest.fixture
def events(folder: Folder) -> Folder:
    """Ten events for each of 100 customers."""
    ids = range(1_000)
    kinds = ["rare" if index == 777 else "usual" for index in ids]
    data = folder.root / "data"
    pl.DataFrame({"id": ids, "customer": [index % 100 for index in ids], "kind": kinds}).write_parquet(
        data / "events.parquet"
    )
    pl.DataFrame({"customer": range(100), "plan": ["basic", "pro"] * 50}).write_parquet(data / "customers.parquet")
    folder.write("flows/main.yaml", FLOW)
    return folder


def rows(folder: Folder, limit: int = 50, node: str = "label", **sample: str) -> pl.DataFrame:
    request = PreviewRequest(node=node, limit=limit, rows=limit, sample=Sample.model_validate(sample))
    return preview_read(folder.workspace(), request)[0]


def test_the_first_and_the_last_rows(events: Folder) -> None:
    assert rows(events)["id"].to_list() == list(range(50))
    assert rows(events, kind="last")["id"].to_list() == list(range(950, 1_000))
    request = PreviewRequest(node="label", rows=3, sample=Sample(kind="last"))
    assert preview_read(events.workspace(), request)[0]["id"].to_list() == [997, 998, 999]


def test_random_rows_come_from_everywhere_and_stay_the_same(events: Folder) -> None:
    found = rows(events, kind="random")
    assert found.height == 50
    assert found["id"].max() > 800
    assert found["customer"].to_list() == [index % 100 for index in found["id"]]
    assert found.equals(rows(events, kind="random"))
    assert rows(events, limit=5_000, kind="random").height == 1_000


def test_a_key_keeps_all_its_rows_and_finds_its_partner(events: Folder) -> None:
    found = rows(events, limit=50, kind="key", by="customer")
    assert set(found["customer"].value_counts()["count"]) == {10}
    assert found["customer"].n_unique() == 5
    assert found["plan"].null_count() == 0


def test_a_filter_finds_rare_rows_and_cuts_only_the_inputs_that_have_its_columns(events: Folder) -> None:
    found = rows(events, limit=100, kind="filter", by="kind = 'rare'")
    assert found.select("id", "plan").rows() == [(777, "pro")]


def test_a_dataset_can_be_sampled_too(events: Folder) -> None:
    assert rows(events, node="events", kind="filter", by="id >= 990").height == 10


def test_a_filter_can_compare_a_time(events: Folder) -> None:
    times = pl.DataFrame({"customer": [1, 2], "at": [datetime(2026, 1, 9), datetime(2026, 2, 9)]})
    times.write_parquet(events.root / "data/events.parquet")
    for by in ("at < '2026-02-01'", "DATE_TRUNC('month', at) = '2026-01-01'"):
        assert rows(events, kind="filter", by=by).select("customer", "plan").rows() == [(1, "pro")]


@pytest.mark.parametrize(
    ("kind", "by", "message"),
    [
        ("key", "custmer", "Column custmer not found. Did you mean customer?"),
        ("filter", "knd = 'rare'", "Column knd not found. Did you mean kind?"),
        ("filter", "DATE_TRUNC('day', knd) > '2026-01-01'", "Column knd not found. Did you mean kind?"),
    ],
)
def test_a_sample_names_a_column_that_is_missing(events: Folder, kind: str, by: str, message: str) -> None:
    with pytest.raises(DefinitionError, match=message.replace("?", r"\?")):
        rows(events, kind=kind, by=by)


def test_the_profile_looks_at_the_whole_sample(events: Folder) -> None:
    request = PreviewRequest(node="label", ops=0, rows=5, limit=800)
    profile = profile_read(events.workspace(), request)
    assert profile.rows == 800
    assert [(column.name, column.distinct) for column in profile.columns] == [
        ("id", 800),
        ("customer", 100),
        ("kind", 2),
    ]
    assert sum(item.count for item in profile.columns[0].histogram) == 800
    assert [item.op for item in profile.columns[2].suggestions] == [
        {"group_by": {"by": ["kind"], "agg": {"rows": "COUNT(*)"}}}
    ]
