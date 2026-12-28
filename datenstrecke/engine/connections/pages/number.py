from typing import ClassVar, Literal

from pydantic import Field

from datenstrecke.engine.connections.pages.base import BasePages, Page, Params


class Number(BasePages):
    """A parameter with the number of the page. An empty page is the end."""

    counts: ClassVar[bool] = True
    type: Literal["number"] = "number"
    param: str = Field(default="page", description="The parameter that takes the number")
    start: int = Field(default=1, ge=0, description="The number of the first page")

    def first(self) -> Params:
        return {self.param: self.start}

    def next(self, page: Page) -> Params | None:
        return {self.param: page.asked[self.param] + 1} if page.rows else None
