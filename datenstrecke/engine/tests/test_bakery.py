"""The example that forecasts: both models must be worth their training, and the plan must follow what is known."""

import shutil
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.engine.flowtest import flow_tests_run
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.reports.reading import report_read
from datenstrecke.engine.templates.bakery_data import holidays_between
from datenstrecke.engine.tests.conftest import Folder

pytestmark = pytest.mark.xdist_group("bakery")

LAST = date(2026, 12, 25)
"""The day of the last sale."""


def test_every_step_was_built(built_bakery: Folder) -> None:
    statuses = built_bakery.statuses  # type: ignore[attr-defined]
    assert set(statuses.values()) == {"inlined", "built"}
    assert not built_bakery.plan().work
    assert built_bakery.check().diagnostics == []


@pytest.mark.parametrize("name", ["sales_model", "revenue_model"])
def test_the_models_beat_the_simple_rules(built_bakery: Folder, name: str) -> None:
    local = built_bakery.local()
    found = local.store().manifest_get(name, local.current()[name])
    assert found
    assert found.report
    assert found.report.leaderboard[0].name not in ("naive", "seasonal_naive")
    assert found.report.warnings == []
    assert found.metrics["mase"] < 0.9


def test_each_series_goes_on_after_the_last_sale(built_bakery: Folder) -> None:
    coming = built_bakery.frame("sales_forecast").filter(pl.col("prediction").is_not_null()).collect()
    assert coming.height == 3 * 5 * 14
    assert (coming["day"].min(), coming["day"].max()) == (LAST + timedelta(days=1), LAST + timedelta(days=14))
    assert coming.filter(pl.col("prediction").is_between("prediction_low", "prediction_high")).height == coming.height


def test_a_new_shop_is_not_in_the_revenue(built_bakery: Folder) -> None:
    months = built_bakery.frame("revenue_months").collect()
    assert months["month"].max() == date(2026, 11, 1)
    assert months.group_by("product").len()["len"].to_list() == [36] * 5


def test_a_planned_promotion_adds_trays(built_bakery: Folder, tmp_path: Path) -> None:
    shutil.copytree(built_bakery.root, tmp_path / "bakery")
    bakery, promotions = Folder(tmp_path / "bakery"), tmp_path / "bakery/data/promotions.csv"
    planned = f"Croissants,{LAST + timedelta(days=1)},{LAST + timedelta(days=14)},30\n"
    promotions.write_text(promotions.read_text() + planned)
    statuses = bakery.build(["baking_plan"])
    assert (statuses["learn_sales"], statuses["plan_baking"]) == ("kept", "built")
    plans = [folder.frame("baking_plan").filter(product="Croissants").collect() for folder in (built_bakery, bakery)]
    assert plans[1]["trays"].sum() > 1.2 * plans[0]["trays"].sum()


def test_every_item_of_the_report_has_numbers(built_bakery: Folder) -> None:
    items = report_read(built_bakery.workspace(), "planning").items
    assert [item.error for item in items if item.error] == []
    assert all(item.table or (item.chart and item.chart.points) for item in items if item.datasets)


def test_flow_tests_pass(built_bakery: Folder) -> None:
    results = flow_tests_run(built_bakery.workspace())
    assert len(results) == 3
    assert all(result.passed for result in results), results


def test_the_files_are_formatted(built_bakery: Folder) -> None:
    for path in ["datenstrecke.yaml", *(f"flows/{name}.yaml" for name in ("sales", "baking", "outlook"))]:
        text = (built_bakery.root / path).read_text()
        assert document_format(text) == text


def test_the_demo_data_knows_the_holidays() -> None:
    import holidays

    assert holidays_between(2024, 2030) == set(holidays.country_holidays("DE", years=range(2024, 2031)))
