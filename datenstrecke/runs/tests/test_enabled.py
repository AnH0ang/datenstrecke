"""Transforms that are left out of a build, and what that means for the ones after them."""

import pytest

from datenstrecke.projects.tests.folders import Folder

FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}

transforms:
  clean:
    type: query
    inputs: {data: orders}
    outputs: {data: cleaned}
    ops: [{filter: amount > 5}]

  sum_up:
    type: sql
    inputs: {t: cleaned}
    outputs: {data: total}
    query: SELECT SUM(amount) AS amount FROM t

  count:
    type: sql
    inputs: {t: total}
    outputs: {data: counted}
    query: SELECT COUNT(*) AS n FROM t

  other:
    type: query
    inputs: {data: orders}
    outputs: {data: few}
    ops: [{limit: 2}]
"""


@pytest.fixture
def folder(folder: Folder) -> Folder:
    folder.write("flows/main.yaml", FLOW)
    return folder


def disable(folder: Folder, name: str) -> None:
    folder.replace("flows/main.yaml", f"  {name}:\n", f"  {name}:\n    enabled: false\n")


def test_what_it_wrote_stays_and_its_readers_go_on(folder: Folder) -> None:
    folder.build()
    disable(folder, "clean")
    assert not folder.plan().work
    folder.replace("flows/main.yaml", "amount > 5", "amount > 15")
    folder.replace("flows/main.yaml", "COUNT(*) AS n", "COUNT(*) AS rows")
    assert folder.build() == {
        "clean": "kept",
        "sum_up": "reused",
        "count": "built",
        "orders": "inlined",
        "other": "reused",
    }
    assert folder.frame("total").collect().item() == 100


def test_nothing_runs_that_needs_what_was_never_built(folder: Folder) -> None:
    disable(folder, "clean")
    assert folder.build() == {"clean": "kept", "sum_up": "kept", "count": "kept", "orders": "inlined", "other": "built"}
    reasons = {step.node: step.reason for step in folder.plan().steps}
    assert reasons["clean"] == "disabled"
    assert reasons["count"] == "needs clean, which is disabled and was never built"
    assert set(folder.local().current()) == {"few"}


def test_it_does_not_run_when_it_is_asked_for_either(folder: Folder) -> None:
    disable(folder, "clean")
    assert folder.actions(["cleaned"], force=True) == {"clean": "keep"}


def test_a_preview_still_shows_what_it_would_write(folder: Folder) -> None:
    disable(folder, "clean")
    assert folder.check().diagnostics == []
    assert folder.frame("total").collect().item() == 100


def test_turning_it_on_again_rebuilds_nothing(folder: Folder) -> None:
    folder.build()
    disable(folder, "clean")
    folder.build()
    folder.replace("flows/main.yaml", "    enabled: false\n", "")
    assert not folder.plan().work


def test_a_plus_asks_for_everything_after_a_target(folder: Folder) -> None:
    assert folder.plan(["cleaned+"]).targets == ["clean", "sum_up", "count"]
    assert folder.plan(["total"]).targets == ["sum_up"]
    assert set(folder.plan(["orders+"]).targets) == {"orders", "clean", "sum_up", "count", "other"}
    assert folder.plan(["main+"]).targets == folder.plan(["main"]).targets


def test_a_plus_does_not_ask_for_what_runs_only_on_request(folder: Folder) -> None:
    folder.replace("flows/main.yaml", "  count:\n", "  count:\n    rebuild: explicit\n")
    assert folder.plan(["cleaned+"]).targets == ["clean", "sum_up"]
