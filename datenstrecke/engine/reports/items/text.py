from typing import Literal

from pydantic import Field

from datenstrecke.engine.reports.items.base import BaseItem, Width


class TextItem(BaseItem):
    """A text between the charts."""

    type: Literal["text"] = "text"
    text: str = Field(description="Markdown")
    width: Width = Field(default="full", description="How much of the page it takes. On a phone it takes all of it")

    def exploration(self) -> None:
        return None
