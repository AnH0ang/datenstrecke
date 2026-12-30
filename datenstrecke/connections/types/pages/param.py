from abc import ABC
from typing import Literal

from pydantic import Field

from datenstrecke.connections.types.pages.base import BasePages


class BaseParamPages(BasePages, ABC):
    """A parameter chooses the page. A search that takes a body often wants it there."""

    sent_in: Literal["address", "body"] = Field(
        default="address",
        exclude_if=lambda place: place == "address",
        description="Where the parameter goes. In a JSON body, page.after is the part after of page",
    )

    @property
    def in_body(self) -> bool:
        return self.sent_in == "body"
