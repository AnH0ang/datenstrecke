from typing import Annotated, Any

from pydantic import Field, NonNegativeInt

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Masking(BaseChange):
    first: NonNegativeInt = Field(default=0, description="How many characters stay readable at the start")
    last: NonNegativeInt = Field(default=0, description="How many characters stay readable at the end")
    character: Annotated[str, Field(min_length=1, max_length=1, description="What hides a character")] = "*"


class Mask(BaseColumnsOp):
    mask: Masking = Field(description="Hides the characters of a text")

    def change(self, column: Any, kit: Kit) -> Any:
        spec = self.mask
        return kit.ds.mask_text(column, first=spec.first, last=spec.last, character=spec.character)
