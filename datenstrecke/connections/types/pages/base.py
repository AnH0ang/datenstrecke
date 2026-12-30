from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar

from pydantic import Field

from datenstrecke.core.family import BaseTyped

type Params = dict[str, Any]


@dataclass(frozen=True)
class Page:
    """What an answer says about the way to the next one."""

    asked: Params = field(default_factory=dict)
    """The parameters that chose this page."""
    body: Any = None
    """The JSON of the answer."""
    rows: int = 0
    link: str = ""
    """The address in the header `Link` with `rel="next"`."""


class BasePages(BaseTyped, ABC):
    """How a service hands out many rows: a page at a time, each with a request of its own."""

    registry: ClassVar[dict[str, Any]] = {}
    counts: ClassVar[bool] = False
    """Whether it asks until a page is empty. Some services answer 404 there."""

    limit: int = Field(default=1000, ge=1, description="At most so many pages. More are an error, so no row gets lost")

    @property
    def in_body(self) -> bool:
        """Whether the parameters of a page belong in the body, and not in the address."""
        return False

    def first(self) -> Params:
        """The parameters of the first page."""
        return {}

    @abstractmethod
    def next(self, page: Page) -> Params | str | None:
        """The parameters or the whole address of the next page. None after the last one."""
