from typing import Literal

from datenstrecke.engine.connections.pages.base import BasePages, Page


class Link(BasePages):
    """The header `Link` of the answer names the next page, as GitHub does it."""

    type: Literal["link"] = "link"

    def next(self, page: Page) -> str | None:
        return page.link or None
