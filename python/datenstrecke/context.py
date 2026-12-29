from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Context:
    """The circumstances of a run."""

    run_date: date
    environment: str
    params: dict[str, Any] = field(default_factory=dict)
    root: Path | None = None
    """The files of the project. Its modules are imported from here."""


def value_read(value: Any) -> Any:
    """A parameter as the engine writes it. A day and a time are marked, because JSON has only text for them."""
    from datetime import datetime

    match value:
        case {"moment": "day", "at": at}:
            return date.fromisoformat(at)
        case {"moment": "time", "at": at}:
            return datetime.fromisoformat(at)
        case _:
            return value
