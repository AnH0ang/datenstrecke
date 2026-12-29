from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.connections.types.place import Place
from datenstrecke.core.family import BaseTyped


class Entry(BaseModel):
    name: str
    path: str
    kind: Literal["directory", "file", "table"]
    size: int | None = None


class BaseConnection(BaseTyped, ABC):
    """A named external store or database."""

    registry: ClassVar[dict[str, Any]] = {}
    secrets: ClassVar[tuple[str, ...]] = ()
    """Fields that never leave the server."""
    tuning: ClassVar[tuple[str, ...]] = ()
    """Fields that do not decide who gets the secrets. After a change of any other one, they have to be given again."""

    @classmethod
    def leads(cls, config: Mapping[str, Any]) -> dict[str, str]:
        """What settings say about where the secrets go, and how safely they get there."""
        fields = cls.model_fields.items()
        known = {"type", *cls.secrets, *cls.tuning}
        return {name: str(config.get(name, field.default)) for name, field in fields if name not in known}

    @classmethod
    def apart(cls, config: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
        """Settings that everybody may see, and the secrets that somebody has written into them."""
        return dict(config), {}

    @abstractmethod
    def identity(self) -> str:
        """Where it points, without secrets. Part of the fingerprint of what reads from it."""

    @abstractmethod
    def scan(self, place: Place) -> pl.LazyFrame: ...

    def head(self, place: Place, rows: int) -> pl.LazyFrame:
        """The first rows, for a check or a preview. Better than `scan` where that reads everything at once."""
        return self.scan(place).head(rows)

    @abstractmethod
    def sink(self, frame: pl.LazyFrame, place: Place) -> None: ...

    @abstractmethod
    def state(self, place: Place) -> str:
        """Changes when the data at the place changes. Empty when nobody can tell, and `refresh` decides."""

    def tells(self, place: Place) -> bool:
        """Whether `state` knows that the data at the place has changed."""
        return True

    def exists(self, place: Place) -> bool:
        """Whether something is there. Only asked of what `state` answers for in either case."""
        return True

    def settled(self, place: Place) -> bool:
        """Whether a new state is complete as soon as it can be seen. A file can be read while it is still written."""
        return True

    @abstractmethod
    def browse(self, prefix: str = "") -> list[Entry]: ...

    def close(self) -> None:
        """Let go of what was opened. It is called after each step, and opens again when it is needed."""
        return
