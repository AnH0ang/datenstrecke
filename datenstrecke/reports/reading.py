"""The numbers of a report."""

from datetime import datetime
from typing import Any

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.messages import message_of, suggest
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.explorations.types.answer import ChartAnswer
from datenstrecke.explorations.types.listing import ListingAnswer, Subtotal, TotalAnswer
from datenstrecke.reports.loading import reports_load
from datenstrecke.runs.workspace import Workspace


class Column(BaseModel):
    name: str
    type: str
    whole: float | None = None
    """The total of all rows, for a column that is shown as its share of it."""


class TableAnswer(BaseModel):
    columns: list[Column]
    rows: list[list[Any]]
    total: int
    """All rows, also the ones that are not shown."""
    totals: list[TotalAnswer] = []
    subtotals: list[Subtotal] = []


class ItemAnswer(BaseModel):
    """What an item shows. One without data has neither a chart nor a table."""

    datasets: list[str] = []
    built_at: datetime | None = None
    """When the oldest snapshot behind it was built. None when everything is read now."""
    chart: ChartAnswer | None = None
    table: TableAnswer | None = None
    error: str = ""


class ReportAnswer(BaseModel):
    items: list[ItemAnswer]


def report_read(workspace: Workspace, name: str) -> ReportAnswer:
    """The numbers of every item, in the order of the report. An item that fails does not stop the others."""
    reports = reports_load(workspace.project)
    if name not in reports:
        raise DefinitionError(f"No report {name}{suggest(name, reports)}")
    loaded = reports[name]
    if loaded.report is None:
        raise DefinitionError(loaded.diagnostics[0].shown())
    return ReportAnswer(items=[item_read(workspace, item.exploration()) for item in loaded.report.items])


def item_read(workspace: Workspace, asked: BaseExploration | None) -> ItemAnswer:
    if asked is None:
        return ItemAnswer()
    datasets = asked.datasets(workspace)
    try:
        found = asked.explore(workspace)
        datasets = asked.datasets_read(workspace)
    except (DefinitionError, StepError, PolarsError, OSError) as error:
        return ItemAnswer(datasets=datasets, error=message_of(error))
    ages = [age for age in (built_at(workspace, name) for name in datasets) if age]
    return ItemAnswer(
        datasets=datasets,
        built_at=min(ages, default=None),
        chart=found.answer if isinstance(found.answer, ChartAnswer) else None,
        table=table_of(found.rows, found.answer)
        if found.rows is not None and isinstance(found.answer, ListingAnswer)
        else None,
    )


def table_of(rows: pl.DataFrame, answer: ListingAnswer) -> TableAnswer:
    # JSON has no word for bytes.
    shown = rows.with_columns(pl.selectors.binary().bin.encode("base64"))
    return TableAnswer(
        columns=[
            Column(name=name, type=str(dtype), whole=answer.wholes.get(name)) for name, dtype in rows.schema.items()
        ],
        rows=[list(row) for row in shown.iter_rows()],
        total=answer.total,
        totals=answer.totals,
        subtotals=answer.subtotals,
    )


def built_at(workspace: Workspace, dataset: str) -> datetime | None:
    """When the oldest snapshot behind a dataset was built. None for what is read in place."""
    project = workspace.project
    if dataset not in project.datasets:
        return None
    manifest = workspace.snapshot(dataset)
    if manifest and project.stored(dataset):
        return manifest.created_at
    read = project.transforms[project.step_of(dataset)].inputs.values() if dataset in project.origins else []
    return min((age for age in (built_at(workspace, name) for name in read) if age), default=None)
