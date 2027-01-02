"""Excel files, and where on a sheet the table is."""

import re

import polars as pl

from datenstrecke.connections.types.file_format import Options, WholeFormat, types_named
from datenstrecke.core.exceptions import DefinitionError

CELLS = re.compile(r"([A-Z]{1,3})([1-9]\d{0,6})(?::([A-Z]{1,3})([1-9]\d{0,6})?)?")


class ExcelFormat(WholeFormat):
    def read(self, content: bytes, options: Options) -> pl.LazyFrame:
        known = types_named({name: value for name, value in options.items() if name != "range"})
        if options.get("range"):
            known["read_options"] = {**cells_found(str(options["range"])), **known.get("read_options", {})}
        return super().read(content, known)


def cells_found(cells: str) -> Options:
    """`A3` is the cell where the header starts, and the table goes on from there. `B4:H60` is all of a table."""
    found = CELLS.fullmatch(cells.strip().upper())
    if not found:
        raise DefinitionError(f"range is a cell such as A3, or cells such as B4:H60, not {cells}", field="options")
    left, top, right, bottom = found.groups()
    first, last, header = column_index(left), column_index(right) if right else None, int(top) - 1
    options: Options = {
        "header_row": header,
        # A column that is empty from top to bottom is not there, so the letters can't be given as they are.
        "use_columns": lambda column: (
            first <= column.absolute_index and (last is None or column.absolute_index <= last)
        ),
    }
    if bottom:
        options["n_rows"] = max(int(bottom) - int(top), 0)
    return options


def column_index(letters: str) -> int:
    """`A` is 0, and `AA` is 26."""
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def column_letters(index: int) -> str:
    letters = ""
    while index >= 0:
        letters, index = chr(ord("A") + index % 26) + letters, index // 26 - 1
    return letters
