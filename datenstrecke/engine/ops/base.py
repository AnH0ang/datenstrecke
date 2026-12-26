from abc import ABC, abstractmethod
from typing import Annotated, Any, ClassVar

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Family

Columns = Annotated[list[str], Field(min_length=1)]


class Op(Family, ABC):
    """One query op. Its single field is its key in YAML."""

    registry: ClassVar[dict[str, type[Family]]] = {}

    @classmethod
    def tag(cls) -> str:
        return next(iter(cls.model_fields))

    @staticmethod
    def tag_of(value: Any) -> str | None:
        if isinstance(value, dict):
            return next(iter(value), None)
        return value.tag() if isinstance(value, Op) else None

    def references(self) -> list[str]:
        """Other nodes the op reads."""
        return []

    @abstractmethod
    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame: ...

    @abstractmethod
    def export(self, context: Context) -> str:
        """The method call as Polars code, without the frame."""


def identifier(reference: str) -> str:
    """A reference as a Python argument name: `split.train` becomes `split_train`."""
    return reference.replace(".", "_")
