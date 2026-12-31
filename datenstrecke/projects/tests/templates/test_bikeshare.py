"""The example with every feature: it must stay complete, and each part must do what the example says."""

import sqlite3
from collections.abc import Iterator
from typing import Any

import polars as pl
import pytest
from pydantic import BaseModel

from datenstrecke.checks import BaseCheck
from datenstrecke.connections.types import BaseConnection
from datenstrecke.core.formatting import document_format
from datenstrecke.flows.check import project_check
from datenstrecke.flows.flowtest import flow_tests_run
from datenstrecke.ops import BaseOp
from datenstrecke.projects.tests.folders import DAY, Folder
from datenstrecke.reports.items import BaseItem
from datenstrecke.reports.items.chart import ChartItem
from datenstrecke.reports.loading import reports_load
from datenstrecke.reports.reading import report_read
from datenstrecke.transforms import BaseTransform
from datenstrecke.transforms.base_single import BaseSingleTransform

pytestmark = pytest.mark.xdist_group("bikeshare")

ACCOUNTS = {
    *("Azure", "Gcs", "S3", "Database.password"),
    *("BigQuery", "Databricks", "Iceberg", "MySql", "Oracle", "Snowflake", "SqlServer"),
    *("GoogleSheets", "HubSpot", "SharePoint"),
    *("Rest", "Sftp", "WebDav", "Place.request", "Place.dataset"),
    *(f"BaseTunneledConnection.ssh_{name}" for name in ("host", "port", "user", "host_key", "password")),
    *(f"BaseTunneledConnection.ssh_{name}" for name in ("private_key", "private_key_passphrase")),
}
"""What only somebody with an account, a server or a second project can use."""


def specs_in(value: Any) -> Iterator[BaseModel]:
    """Every part of a definition, however deep."""
    if isinstance(value, BaseModel):
        yield value
        value = [getattr(value, name) for name in type(value).model_fields]
    for item in value.values() if isinstance(value, dict) else value if isinstance(value, list | tuple) else ():
        yield from specs_in(item)


def field_name(spec: type[BaseModel], field: str) -> str:
    """A field by the class that declares it, so that what several types share has to be used only once."""
    owner = next(base for base in reversed(spec.__mro__) if field in getattr(base, "model_fields", ()))
    return f"{owner.__name__}.{field}"


def test_uses_every_feature(built_bikeshare: Folder) -> None:
    project, connections = built_bikeshare.project(), built_bikeshare.local().connections()
    # A transform that is one op uses the op as well.
    single = [item.steps() for item in project.transforms.values() if isinstance(item, BaseSingleTransform)]
    reports = [loaded.report for loaded in reports_load(project).values()]
    parts = [project.manifest, project.datasets, project.transforms, project.notes, connections, single, reports]
    specs = list(specs_in(parts))
    types = {type(spec) for spec in specs}
    families = (BaseTransform, BaseOp, BaseCheck, BaseConnection, BaseItem)
    unused = {member.__name__ for family in families for member in family.registry.values() if member not in types}
    known = {field_name(kind, name) for kind in types for name in kind.model_fields}
    unused |= known - {field_name(type(spec), name) for spec in specs for name in spec.model_fields_set}
    assert unused == ACCOUNTS
    kinds = ChartItem.model_json_schema()["properties"]["kind"]["enum"]
    assert {spec.kind for spec in specs if isinstance(spec, ChartItem)} == set(kinds)


def test_every_step_is_built_and_one_waits_for_a_person(built_bikeshare: Folder) -> None:
    statuses = built_bikeshare.statuses  # type: ignore[attr-defined]
    others = {name: status for name, status in statuses.items() if status not in ("built", "inlined")}
    assert others == {"plan_workshop": "waiting", "export_repairs": "kept"}
    assert built_bikeshare.approved["plan_workshop"] == "reused"  # type: ignore[attr-defined]
    assert not built_bikeshare.plan(env="prod").work


def test_every_check_passed(built_bikeshare: Folder) -> None:
    local = built_bikeshare.local("prod")
    results = [check for item in local.current().items() for check in local.store().checks_get(*item).values()]
    assert [f"{check.node} {check.label}: {check.detail}" for check in results if check.status != "passed"] == []


@pytest.mark.parametrize("name", ["demand", "fleet"])
def test_every_item_of_a_report_has_numbers(built_bikeshare: Folder, name: str) -> None:
    items = report_read(built_bikeshare.workspace(env="prod"), name).items
    assert [item.error for item in items if item.error] == []
    assert all(item.built_at and (item.table or (item.chart and item.chart.points)) for item in items if item.datasets)


def test_check_is_clean(built_bikeshare: Folder) -> None:
    assert project_check(built_bikeshare.workspace(env="prod")).diagnostics == []


def test_results_reach_every_kind_of_place(built_bikeshare: Folder) -> None:
    data = built_bikeshare.root / "data"
    history = pl.read_delta(str(data / "warehouse/demand/station_days"))
    assert history.height == history.select("station_id", "day").n_unique()
    assert pl.read_parquet(data / f"warehouse/forecast/{DAY}.parquet").height == 24 * 7
    assert pl.read_csv(data / "warehouse/reports/busiest_stations.csv", separator=";").height == 10
    assert "probability_urgent" in pl.read_json(data / "warehouse/triage/open_tickets.json").columns
    with sqlite3.connect(data / "fleet/dev.db") as fleet:
        orders = fleet.execute("SELECT planned_on, COUNT(*), COUNT(DISTINCT bike_id) FROM work_orders").fetchall()
    # The build before the approval wrote nothing, and the one after it wrote every bike once.
    assert orders[0][0] == DAY.isoformat()
    assert orders[0][1] == orders[0][2] > 0


def test_both_systems_count_once(built_bikeshare: Folder) -> None:
    root = built_bikeshare.root / "data/lake"
    archive = pl.read_csv(root / "archive/trips_final.csv", separator=";")["TripNo"]
    app = pl.read_parquet(root / "trips/*.parquet").drop_nulls("bike_id")["trip_id"]
    assert len(set(archive) & set(app)) > 0
    local = built_bikeshare.local("prod")
    kept = [local.store().manifest_get(name, local.current()[name]) for name in ("trips", "trips_rejected")]
    # A trip whose bike the app lost is still in the archive.
    assert sum(manifest.rows for manifest in kept if manifest and manifest.rows) == len(set(archive) | set(app))


def test_the_model_beats_the_simple_rule(built_bikeshare: Folder) -> None:
    local = built_bikeshare.local("prod")
    found = local.store().manifest_get("demand_comparison", local.current()["demand_comparison"])
    assert found
    assert local.store().scan(found).collect()["share_of_baseline"].item() < 0.95


def test_places_written_by_hand_are_found(built_bikeshare: Folder) -> None:
    local = built_bikeshare.local("prod")
    found = local.store().manifest_get("reports", local.current()["reports"])
    assert found
    reports = local.store().scan(found).collect()
    # The station with the most similar name is the one that is close by, although four in ten have a typing error.
    assert reports.filter(pl.col("name") == pl.col("name_typed")).height == reports.height > 300
    assert (reports["name_similarity"] < 1).any()


def test_flow_tests_pass(built_bikeshare: Folder) -> None:
    results = flow_tests_run(built_bikeshare.workspace())
    assert len(results) == 8
    assert all(result.passed for result in results), results


def test_the_files_are_formatted(built_bikeshare: Folder) -> None:
    root = built_bikeshare.root
    for path in [root / "datenstrecke.yaml", *(root / "flows").iterdir(), *(root / "reports").iterdir()]:
        assert document_format(path.read_text()) == path.read_text(), path.name
