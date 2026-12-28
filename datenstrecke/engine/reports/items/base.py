from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.explorations import BaseExploration
from datenstrecke.engine.family import BaseTyped

type Width = Literal["quarter", "third", "half", "two_thirds", "full"]


class BaseItem(BaseTyped, ABC):
    """One part of a report."""

    registry: ClassVar[dict[str, Any]] = {}

    title: str = Field(default="", description="Its heading. A chart without one says what it shows")
    width: Width = Field(default="half", description="How much of the page it takes. On a phone it takes all of it")

    def problems(self) -> Iterable[tuple[str, str]]:
        """Fields that don't fit together, each with a message."""
        return []

    @abstractmethod
    def exploration(self) -> BaseExploration | None:
        """The question about the data that it answers. None for one that shows no data."""
