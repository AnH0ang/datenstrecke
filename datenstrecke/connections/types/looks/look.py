from typing import Any

from pydantic import BaseModel

SHOWN = 20
"""How many rows a look shows."""
WIDTH = 30
"""How many cells of a row it shows."""
TEXT = 80
"""How many characters of a cell."""


class Line(BaseModel):
    """One row of a file as it stands there, before anybody has said what the columns are."""

    number: int
    """Where it is in the file, counted from 1 as Excel and every editor do."""
    cells: list[str]


class FileLook(BaseModel):
    """What the start of a file says about how to read it."""

    options: dict[str, Any] = {}
    """What stands in the options of a dataset that reads it. Nothing when Polars reads it well by itself."""
    lines: list[Line] = []
    header: int = 1
    """The number of the line with the names of the columns."""
    letters: list[str] = []
    """What the columns of a sheet are called, from the first one that holds anything."""
    sheet: str = ""
    """The sheet that the lines are from."""
    sheets: list[str] = []
    unsure: list[str] = []
    """Columns whose numbers can be read in two ways, such as 1.234."""


def header_find(lines: list[Line]) -> Line | None:
    """The first line that names most of the columns. A title above a table fills only a cell or two."""
    width = max((filled(line) for line in lines), default=0)
    return next((line for line in lines if filled(line) * 3 > width * 2), None)


def filled(line: Line) -> int:
    return sum(1 for cell in line.cells if cell.strip())


def lines_shown(lines: list[Line]) -> list[Line]:
    return [Line(number=line.number, cells=[cell[:TEXT] for cell in line.cells[:WIDTH]]) for line in lines[:SHOWN]]
