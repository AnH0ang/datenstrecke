"""What an email consists of, whatever a program can show of it."""

from dataclasses import dataclass, field
from typing import Literal

type Kind = Literal["row", "subtotal", "total"]


@dataclass(frozen=True)
class Head:
    text: str
    number: bool = False


@dataclass(frozen=True)
class Line:
    cells: list[str]
    kind: Kind = "row"


@dataclass(frozen=True)
class Figure:
    """One number with its name."""

    title: str
    value: str
    note: str = ""


@dataclass(frozen=True)
class Figures:
    """Key figures that follow each other. They stand side by side."""

    items: list[Figure]

    @property
    def pairs(self) -> list[list[Figure]]:
        """Two in a row, which is what fits on a phone."""
        return [self.items[at : at + 2] for at in range(0, len(self.items), 2)]


@dataclass(frozen=True)
class Grid:
    """A table, or the numbers of a chart as one."""

    title: str
    head: list[Head] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    note: str = ""

    @property
    def rows(self) -> list[tuple[str, list[tuple[str, bool]]]]:
        """Each line with its kind, and each cell with whether it stands in a column of numbers."""
        numbers = [head.number for head in self.head]
        return [(line.kind, [*zip(line.cells, numbers, strict=True)]) for line in self.lines]


@dataclass(frozen=True)
class Prose:
    title: str
    text: str
    """Markdown."""


type Block = Figures | Grid | Prose
