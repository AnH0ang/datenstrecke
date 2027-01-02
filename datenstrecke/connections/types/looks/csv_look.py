import codecs
import csv
import io
from collections import Counter
from typing import Any

from datenstrecke.connections.types.looks.look import FileLook, Line, header_find, lines_shown
from datenstrecke.connections.types.looks.values import codes_find, dates_plain, signs_find, signs_unsure

ROWS = 10_000
"""How many rows say what the columns hold."""
SIGNS = ",;\t|"
OLD = ("cp1252", "cp850")
"""What Windows and DOS programs write in Western Europe."""


def csv_look(content: bytes, *, whole: bool = True, usual: str = ",") -> FileLook:
    """`usual` separates the values of the file when nobody says anything."""
    encoding = encoding_find(content)
    text = codecs.getincrementaldecoder(encoding)("replace").decode(content, final=whole)
    if not whole:
        # Its last line is cut off somewhere.
        text = text[: text.rfind("\n") + 1]
    separator = separator_find(text, usual)
    lines = lines_read(text, separator)
    header = header_find(lines[:50])
    if header is None:
        return FileLook()
    below = [line.cells for line in lines if line.number > header.number and any(line.cells)]
    columns = {
        name: [row[index].strip() for row in below if index < len(row) and row[index].strip()]
        for index, name in enumerate(header.cells)
        if name
    }
    signs = signs_find(list(columns.values()), separator)
    options: dict[str, Any] = {}
    if separator != usual:
        options["separator"] = separator
    if encoding != "utf-8":
        options["encoding"] = encoding
    if header.number > 1:
        options["skip_lines"] = header.number - 1
    if signs:
        options |= {"decimal_comma": True} if signs.decimal == "," else {}
        options["thousands"] = signs.thousands
    if dates_plain(list(columns.values())):
        options["try_parse_dates"] = True
    if codes := codes_find(columns):
        options["schema_overrides"] = dict.fromkeys(codes, "String")
    unsure = [] if signs else signs_unsure(columns, separator)
    return FileLook(options=options, lines=lines_shown(lines), header=header.number, unsure=unsure)


def encoding_find(content: bytes) -> str:
    """UTF-8 is hard to hit by chance, so it is that if it can be. The older ones have no mark."""
    if content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    try:
        codecs.getincrementaldecoder("utf-8")().decode(content, final=False)
    except UnicodeDecodeError:
        return max(OLD, key=lambda name: umlauts(content.decode(name, "replace")))
    return "utf-8"


def umlauts(text: str) -> int:
    return sum(text.count(letter) for letter in "äöüÄÖÜß")


def separator_find(text: str, usual: str) -> str:
    """The sign that cuts the most lines into the same number of values."""
    start = text[: 64 * 1024]
    signs = [usual, *(sign for sign in SIGNS if sign != usual)]

    def fit(sign: str) -> tuple[int, int]:
        widths = Counter(len(row) for row in csv.reader(io.StringIO(start), delimiter=sign) if len(row) > 1)
        return max(((count, width) for width, count in widths.items()), default=(0, 0))

    return max(signs, key=fit)


def lines_read(text: str, separator: str) -> list[Line]:
    """The first rows, each with the number of the line where it starts."""
    reader, lines, before = csv.reader(io.StringIO(text, newline=""), delimiter=separator), [], 0
    for cells in reader:
        lines.append(Line(number=before + 1, cells=cells))
        before = reader.line_num
        if len(lines) == ROWS:
            break
    return lines
