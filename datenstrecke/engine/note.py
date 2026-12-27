from typing import Literal

from pydantic import Field

from datenstrecke.engine.dataset import Name
from datenstrecke.engine.family import BaseSpec


class Note(BaseSpec):
    """A remark on the canvas. It changes nothing in a build."""

    text: str = Field(description="What it says")
    near: Name | None = Field(default=None, description="The dataset or the transform that it stands beside")
    color: Literal["yellow", "blue", "green", "pink"] = "yellow"
