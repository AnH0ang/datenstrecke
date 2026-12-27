"""What a build does with the rows of a dataset."""

import shutil
from pathlib import Path

import polars as pl
from pytest_benchmark.fixture import BenchmarkFixture

from datenstrecke.benchmarks.conftest import DAY, folder_write
from datenstrecke.benchmarks.project import files_make
from datenstrecke.engine.checks import BaseCheck, Subject
from datenstrecke.engine.executor import StepResult, plan_run
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.statistics import statistics
from datenstrecke.engine.verify import aggregate


def test_statistics(benchmark: BenchmarkFixture, rows: pl.DataFrame) -> None:
    found = benchmark(statistics, rows.lazy(), rows.height)
    assert [column.name for column in found] == rows.columns


def test_checks(benchmark: BenchmarkFixture, rows: pl.DataFrame) -> None:
    """The one aggregation that the checks of a dataset share."""
    definitions = [
        {"unique": ["order_id"]},
        {"not_null": ["customer_id", "day", "amount"]},
        {"expr": "amount >= 0 AND amount < 1000"},
        {"accepted_values": {"kind": [f"kind {n}" for n in range(12)]}},
        {"row_count": {"min": 1}},
    ]
    checks = {f"c{index}": BaseCheck.parse(item) for index, item in enumerate(definitions)}
    found = benchmark(aggregate, rows.lazy(), checks, Context(run_date=DAY))
    assert found["c2"] == {"broken": 0}


def test_drift(benchmark: BenchmarkFixture, rows: pl.DataFrame) -> None:
    """The check that compares every column with the snapshot before."""
    check = BaseCheck.parse({"drift": {"against": "previous"}})
    before = rows.drop("note").lazy()
    subject = Subject(frame=before, context=Context(run_date=DAY), references={"previous": before})
    assert benchmark(check.verdict, {}, subject).status == "passed"


def test_build(benchmark: BenchmarkFixture, rows: pl.DataFrame, tmp_path: Path) -> None:
    """A flow from its files to its snapshots, with statistics and checks."""
    folder_write(tmp_path / "shop", files_make(flows=1), rows)
    local = LocalProject(tmp_path / "shop")

    def build() -> list[StepResult]:
        workspace = local.workspace(DAY)
        return plan_run(workspace, plan_create(workspace, []), publish=local.publish)

    results = benchmark.pedantic(build, setup=lambda: shutil.rmtree(local.state, ignore_errors=True), rounds=10)
    assert "built" in {result.status for result in results}
