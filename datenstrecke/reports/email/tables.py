from datenstrecke.explorations.types.listing import TotalAnswer
from datenstrecke.reports.email.blocks import Grid, Head, Kind, Line
from datenstrecke.reports.email.words import cell_text, numeric, total_text
from datenstrecke.reports.items.table import TableItem
from datenstrecke.reports.reading import Column, TableAnswer

MOST = 50
"""How many rows an email shows. Mail programs cut a message that is too long."""


def table_block(item: TableItem, answer: TableAnswer) -> Grid:
    """The rows of a table with its totals."""
    columns, lines = answer.columns, []
    rows = answer.rows[:MOST]
    ends = {min(group.after, len(rows)): group for group in reversed(answer.subtotals)}
    for number, row in enumerate(rows, start=1):
        lines.append(Line([cell_text(value, column) for value, column in zip(row, columns, strict=True)]))
        if group := ends.get(number):
            at = next(place for place, column in enumerate(columns) if column.name == group.column)
            lines.append(totals_line(columns, group.totals, at, f"Total of {lines[-1].cells[at]}", "subtotal"))
    if answer.totals and rows:
        named = {total.column for total in answer.totals}
        free = next((place for place, column in enumerate(columns) if column.name not in named), None)
        lines.append(totals_line(columns, answer.totals, free, "Total", "total"))
    head = [Head(column.name, number=numeric(column)) for column in columns]
    return Grid(item.title or "Table", head, lines, note_of(answer, len(rows)))


def totals_line(columns: list[Column], totals: list[TotalAnswer], at: int | None, label: str, kind: Kind) -> Line:
    found = {total.column: total for total in totals}
    cells = [total_text(found[column.name], column) if column.name in found else "" for column in columns]
    if at is not None:
        cells[at] = label
    return Line(cells, kind)


def note_of(answer: TableAnswer, shown: int) -> str:
    """How many rows there are, and that the numbers below the table are about all of them."""
    if shown >= answer.total:
        return f"{answer.total:,} rows"
    counting = ["totals"] if answer.totals else []
    counting += ["shares"] if any(column.whole is not None for column in answer.columns) else []
    note = f"{shown:,} of {answer.total:,} rows"
    return f"{note} · {' and '.join(counting)} count all of them" if counting else note
