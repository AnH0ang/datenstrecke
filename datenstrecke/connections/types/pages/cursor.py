import re
from typing import Literal

from pydantic import Field

from datenstrecke.connections.types.pages.base import Page, Params
from datenstrecke.connections.types.pages.param import BaseParamPages
from datenstrecke.connections.types.tree import tree_pick
from datenstrecke.core.exceptions import DefinitionError


class Cursor(BaseParamPages):
    """A mark in the answer that leads to the next page, or the address of that page."""

    type: Literal["cursor"] = "cursor"
    cursor: str = Field(description="Where the mark is in the answer, such as meta.next. The last page has none")
    param: str = Field(default="", description="The parameter that takes the mark. An address needs none")

    def next(self, page: Page) -> Params | str | None:
        mark = tree_pick(page.body, self.cursor)
        if mark in (None, "", False):
            return None
        if isinstance(mark, str) and re.match(r"https?://|[/?]", mark) and not self.param:
            return mark
        if not self.param:
            raise DefinitionError(
                f"{self.cursor} is {mark!r} and no address. Name the parameter that takes it", field="request.pages"
            )
        # Some services send the last mark again, with no rows.
        return None if page.asked == {self.param: mark} and not page.rows else {self.param: mark}
