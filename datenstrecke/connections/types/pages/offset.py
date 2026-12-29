from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.connections.types.pages.base import Page, Params
from datenstrecke.connections.types.pages.param import BaseParamPages


class Offset(BaseParamPages):
    """A parameter with the number of rows to skip. An empty page is the end."""

    counts: ClassVar[bool] = True
    type: Literal["offset"] = "offset"
    param: str = Field(default="offset", description="The parameter that takes the number of rows to skip")

    def first(self) -> Params:
        return {self.param: 0}

    def next(self, page: Page) -> Params | None:
        """By the rows that came, because a service may send fewer than it was asked for."""
        return {self.param: page.asked[self.param] + page.rows} if page.rows else None
