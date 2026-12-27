"""What the benchmarks measure: a large project, rows, and a history on the server."""

from datetime import date, datetime
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.benchmarks.project import files_make
from datenstrecke.engine.executor import plan_run
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.workspace import Workspace

DAY = date(2026, 6, 30)


@pytest.fixture(scope="session")
def files() -> dict[str, str]:
    """A project with 100 nodes."""
    return files_make(flows=10)


@pytest.fixture(scope="session")
def rows() -> pl.DataFrame:
    """100,000 orders with a column of every common type."""
    number = pl.int_range(100_000)
    return pl.select(
        order_id=number,
        customer_id=number * 7919 % 5_000,
        day=pl.date(2026, 1, 1) + pl.duration(days=number % 180),
        placed_at=pl.lit(datetime(2026, 1, 1)) + pl.duration(seconds=number * 151),
        amount=(number * 31 % 10_007) / 100,
        discount=pl.when(number % 3 == 0).then((number % 50) / 100),
        kind=pl.lit("kind ") + (number % 12).cast(pl.String),
        note=pl.lit("note ") + number.cast(pl.String),
        paid=number % 5 > 0,
    )


@pytest.fixture(scope="session")
def built(tmp_path_factory: pytest.TempPathFactory, files: dict[str, str], rows: pl.DataFrame) -> Workspace:
    """The project after a build, with nothing left to do. Benchmarks must not change it."""
    folder = tmp_path_factory.mktemp("benchmarks") / "shop"
    folder_write(folder, files, rows)
    local = LocalProject(folder)
    workspace = local.workspace(DAY)
    results = plan_run(workspace, plan_create(workspace, []), publish=local.publish)
    assert {result.status for result in results} <= {"built", "inlined"}
    return local.workspace(DAY)


def folder_write(folder: Path, files: dict[str, str], rows: pl.DataFrame) -> None:
    """A project on disk, with the data that its connection reads."""
    for path, text in {**files, "connections.yaml": "files: {type: local, root: data}\n"}.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    (folder / "data").mkdir()
    rows.write_parquet(folder / "data" / "orders.parquet")
    pl.select(
        customer_id=pl.int_range(5_000), country=pl.lit("country ") + (pl.int_range(5_000) % 20).cast(pl.String)
    ).write_parquet(folder / "data" / "customers.parquet")
