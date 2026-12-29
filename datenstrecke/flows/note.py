from pydantic import Field

from datenstrecke.core.color import Color
from datenstrecke.core.family import BaseSpec
from datenstrecke.core.names import Name


class Note(BaseSpec):
    """A remark on the canvas. It changes nothing in a build."""

    text: str = Field(description="What it says")
    near: Name | None = Field(default=None, description="The dataset or the transform that it stands beside")
    color: Color = "yellow"
