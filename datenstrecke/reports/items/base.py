from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import Any, ClassVar, Literal

from pydantic import Field

from datenstrecke.core.family import BaseTyped, unset
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.reports.place import Place

type Width = Literal["quarter", "third", "half", "two_thirds", "full"]


class BaseItem(BaseTyped, ABC):
    """One part of a report."""

    registry: ClassVar[dict[str, Any]] = {}

    title: str = Field(default="", description="Its heading. A chart without one says what it shows")
    hide_title: bool = Field(default=False, description="Leaves the heading out on the page, for more room below it")
    note: str = Field(
        default="", exclude_if=unset, description="A sentence below the heading, such as how a number is counted"
    )
    width: Width = Field(default="half", description="How much of the page it takes. On a phone it takes all of it")
    place: Place | None = Field(
        default=None,
        exclude_if=unset,
        description="Where it stands on the page and how large it is. Without it, items follow each other",
    )

    def problems(self) -> Iterable[tuple[str, str]]:
        """Fields that don't fit together, each with a message."""
        return []

    @abstractmethod
    def exploration(self) -> BaseExploration | None:
        """The question about the data that it answers. None for one that shows no data."""
