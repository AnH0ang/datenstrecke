"""What a document consists of, whatever it is written as."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Table:
    head: list[str]
    rows: list[list[Any]]


@dataclass(frozen=True)
class Section:
    title: str
    text: str = ""
    points: list[str] = field(default_factory=list)
    table: Table | None = None
    bars: list[tuple[str, float]] = field(default_factory=list)
    """Names with their numbers, which a page draws beside each other. A text has them as a table."""

    @property
    def empty(self) -> bool:
        return not (self.text or self.points or self.bars or (self.table and self.table.rows))


@dataclass(frozen=True)
class Document:
    title: str
    subtitle: str
    figures: list[tuple[str, float]]
    """The numbers that come first."""
    sections: list[Section]
    curves: dict[str, list[list[float]]]
    """What only a page can draw, by the name that the report of an evaluation has for it."""
    outcome: str = ""
    """The class that the curves are about."""
    source: str = ""
    """The evaluation that the curves come from."""
