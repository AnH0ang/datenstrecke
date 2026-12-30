from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from django.template.loader import render_to_string

from datenstrecke.reports.email.blocks import Block, Figure, Figures, Grid, Prose
from datenstrecke.reports.email.charts import chart_block, title_of
from datenstrecke.reports.email.plain import letter_text
from datenstrecke.reports.email.tables import table_block
from datenstrecke.reports.email.texts import markdown_html
from datenstrecke.reports.items import BaseItem
from datenstrecke.reports.items.chart import ChartItem
from datenstrecke.reports.items.table import TableItem
from datenstrecke.reports.items.text import TextItem
from datenstrecke.reports.reading import ItemAnswer, ReportAnswer
from datenstrecke.reports.report import Report


@dataclass(frozen=True)
class Letter:
    subject: str
    text: str
    html: str


def letter_write(*, report: Report, answer: ReportAnswer, project: str, link: str, warnings: list[str]) -> Letter:
    """The email of a report. `warnings` say which of its data is too old."""
    blocks = [*blocks_joined(map(item_block, report.items, answer.items))]
    ages = [item.built_at for item in answer.items if item.built_at]
    # The line of a subject can't be broken, and neither can the one of a heading.
    title = " ".join(report.title.split())
    context = {
        "title": title,
        "description": report.description,
        "age": age_text(ages),
        "warnings": warnings,
        "link": link,
        "reason": f"The project {project} sends this report after a build in prod has renewed its data.",
    }
    shown = [
        {
            "kind": type(block).__name__.lower(),
            "block": block,
            "html": markdown_html(block.text) if isinstance(block, Prose) else "",
        }
        for block in blocks
    ]
    html = render_to_string("reports/email.html", {**context, "blocks": shown})
    return Letter(subject=f"{project}: {title}", text=letter_text(blocks=blocks, **context), html=html)


def item_block(item: BaseItem, answer: ItemAnswer) -> Block | Figure:
    if isinstance(item, TextItem):
        return Prose(item.title, item.text)
    if answer.error:
        named = item.title or (title_of(item) if isinstance(item, ChartItem) else "Table")
        return Grid(named, note=f"No numbers: {answer.error}")
    if isinstance(item, ChartItem) and answer.chart:
        return noted(chart_block(item, answer.chart), item.note)
    if isinstance(item, TableItem) and answer.table:
        return noted(table_block(item, answer.table), item.note)
    # A kind of item that came later than this email.
    return Grid(item.title, note="Only the page of the report shows this")


def noted(block: Figure | Grid, note: str) -> Figure | Grid:
    """With what its author says about it, before what the numbers say themselves."""
    return replace(block, note=" · ".join(filter(None, [note, block.note])))


def blocks_joined(blocks: Iterable[Block | Figure]) -> Iterator[Block]:
    """Key figures that follow each other as one block."""
    figures: list[Figure] = []
    for block in blocks:
        if isinstance(block, Figure):
            figures.append(block)
            continue
        if figures:
            yield Figures([*figures])
            figures.clear()
        yield block
    if figures:
        yield Figures(figures)


def age_text(ages: list[datetime]) -> str:
    if not ages:
        return ""
    oldest, newest = min(ages).astimezone(UTC), max(ages)
    newer = " or newer" if (newest - oldest).total_seconds() > 3600 else ""
    return f"Data of {oldest.day} {oldest:%b %Y, %H:%M} UTC{newer}"
