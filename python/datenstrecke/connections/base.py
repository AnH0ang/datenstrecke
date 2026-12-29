from abc import ABC, abstractmethod
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.connections.place import Place
from datenstrecke.spec import BaseTyped


class Entry(BaseModel):
    name: str
    path: str
    kind: Literal["directory", "file", "table"]
    size: int | None = None


class BaseConnection(BaseTyped, ABC):
    """A named external store or database."""

    registry: ClassVar[dict[str, Any]] = {}

    @abstractmethod
    def scan(self, place: Place) -> pl.LazyFrame: ...

    @abstractmethod
    def sink(self, frame: pl.LazyFrame, place: Place) -> None: ...

    @abstractmethod
    def state(self, place: Place) -> str:
        """Changes when the data at the place changes. Empty when nobody can tell, and `refresh` decides."""

    @abstractmethod
    def browse(self, prefix: str = "") -> list[Entry]: ...


def given(**options: Any) -> dict[str, Any]:
    """The options that have a value. The credentials of the machine stand in for the others."""
    return {name: value for name, value in options.items() if value}
