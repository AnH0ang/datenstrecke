"""Datasets of other projects, as the engine sees them: with what the server has told it, or without a server."""

from dataclasses import replace
from pathlib import Path

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.connections.types import Place
from datenstrecke.connections.types.shared import SHARED, SharedDatasets, SharedSnapshot
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.flows.check import project_check
from datenstrecke.flows.dataset import Dataset
from datenstrecke.projects.tests.folders import Folder, flow
from datenstrecke.runs.workspace import Workspace

FLOW = """
datasets:
  sales: {dataset: shop/totals}
transforms:
  best: {type: query, inputs: {data: sales}, outputs: {data: top}, ops: [{limit: 1}]}
"""


def served(folder: Folder, **snapshots: SharedSnapshot) -> Workspace:
    """As on the server, where `a__b` is the dataset `b` of the project `a`."""
    workspace = folder.workspace()
    shared = SharedDatasets(snapshots={name.replace("__", "/"): value for name, value in snapshots.items()})
    connections = {**workspace.context.connections, SHARED: shared}
    return replace(workspace, context=replace(workspace.context, connections=connections))


def test_a_laptop_says_that_it_takes_the_server(folder: Folder):
    """The check goes on, so that it can run in CI. Nothing can be built."""
    folder.write("datenstrecke.yaml", "version: 2\nproject: finance\n")
    folder.write("flows/main.yaml", FLOW)
    checked = folder.check()
    [found] = checked.diagnostics
    assert (found.severity, found.code, found.node) == ("warning", "needs_server", "sales")
    assert "Only the server knows shop/totals" in found.message
    assert checked.schemas == {}
    with pytest.raises(DefinitionError, match="Only the server can read shop/totals"):
        folder.plan()


def test_the_rows_stay_where_they_are(tmp_path: Path):
    pl.DataFrame({"id": [1, 2]}).write_parquet(tmp_path / "rows.parquet")
    known = SharedSnapshot(fingerprint="abc", file=str(tmp_path / "rows.parquet"))
    shared = SharedDatasets(snapshots={"shop/totals": known, "shop/new": SharedSnapshot()})
    place = Place(dataset="shop/totals")
    assert shared.scan(place).collect().height == 2
    assert (shared.state(place), shared.exists(place), shared.tells(place)) == ("abc", True, True)
    assert not shared.exists(Place(dataset="shop/new"))
    with pytest.raises(DefinitionError, match="shop/new has no snapshot in prod yet"):
        shared.scan(Place(dataset="shop/new"))
    with pytest.raises(DefinitionError, match="No project shares shop/other with this one"):
        shared.state(Place(dataset="shop/other"))
    with pytest.raises(DefinitionError, match="only be read"):
        shared.sink(pl.LazyFrame(), place)


CIRCLE = """
datasets:
  sales: {dataset: shop/totals}
  rates: {dataset: bank/rates}
transforms:
  one: {type: query, inputs: {data: sales}, outputs: {data: given}, ops: [{limit: 1}]}
  two: {type: query, inputs: {data: rates}, outputs: {data: returned}, ops: [{limit: 1}]}
"""


def test_a_circle_can_leave_the_project_twice(folder: Folder):
    """`given` goes to the bank, comes back as `rates`, leaves as `returned`, and comes back as `sales`."""
    folder.write("datenstrecke.yaml", "version: 2\nproject: finance\n")
    folder.write("flows/main.yaml", CIRCLE)
    rows = folder.root / "rows.parquet"
    pl.DataFrame({"id": [1]}).write_parquet(rows)

    def errors(sales: list[str], rates: list[str]) -> list[str | None]:
        made = {"fingerprint": "x", "file": str(rows)}
        shared = {
            "shop__totals": SharedSnapshot(**made, comes_from=sales),
            "bank__rates": SharedSnapshot(**made, comes_from=rates),
        }
        return [item.node for item in project_check(served(folder, **shared)).diagnostics if item.code == "cycle"]

    assert errors([], []) == errors(["returned"], []) == errors(["given_before"], ["given"]) == []
    assert errors(["returned"], ["given"]) == ["sales", "rates"]
    assert errors(["given"], []) == ["sales"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a: {dataset: totals}", "totals is not a dataset of another project. Write PROJECT/DATASET"),
        ("a: {dataset: shop/a}", "shop/a is part of this project. Read a by its name"),
        ("a: {dataset: x/a, path: b.csv}", "path does not go with dataset"),
        ("a: {dataset: x/a, refresh: 1h}", "refresh does not go with dataset"),
        ("a: {dataset: x/a, connection: files}", "connection does not go with dataset"),
        ("a: {connection: files, path: a.csv, shared: true}", "Other projects read a snapshot. Set `stored: true`"),
        ("a: {dataset: x/a, shared: [b]}", "Other projects read a snapshot. Set `stored: true`"),
        ("a: {dataset: x/a, checks: [{unique: [id]}]}", "Checks need a snapshot"),
        ("a: {connection: db, table: a, shared: [B b]}", "B b is not the name of a project"),
        ("a: {dataset: x/a, max_age: 1h}", ""),
        ("a: {dataset: x/a, stored: true, shared: [b], checks: [{unique: [id]}]}", ""),
        ("a: {connection: db, table: a, shared: false}", ""),
    ],
)
def test_what_goes_together(text, message):
    found = [item.message for item in flow(text).diagnostics]
    assert (message in found[0]) if message else found == []


def test_only_a_table_that_is_whole_can_be_shared():
    transforms = "t: {type: query, inputs: {data: a}, outputs: {data: b}, ops: [{limit: 1}]}"
    source = "a: {connection: files, path: a.csv}\n"
    added = "b: {connection: lake, path: b, format: delta, mode: append, shared: true}"
    [found] = flow(source + added, transforms).diagnostics
    assert "written with mode append, so a snapshot holds one build and cannot be shared" in found.message
    [found] = flow(source + "b: {dataset: x/b}", transforms).diagnostics
    assert found.message == "A dataset of another project can only be read, but t writes b"
    train = "m: {type: train_clusters, inputs: {data: a}, outputs: {model: b}, features: [x]}"
    assert any(
        "Only a table can be shared" in item.message for item in flow(source + "b: {shared: true}", train).diagnostics
    )


def test_sharing_changes_no_fingerprint():
    plain = Dataset(connection="db", table="a")
    assert Dataset(connection="db", table="a", shared=["b"]).place == plain.place
    assert not {"shared", "dataset"} & set(plain.model_dump())
    with pytest.raises(ValidationError):
        Dataset(shared="everybody")  # type: ignore[arg-type]
