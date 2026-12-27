import re
from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.fields import Pattern
from datenstrecke.engine.ops.kit import Kit


class Replacing(BaseChange):
    find: Pattern = Field(description="The text to find")
    to: str = Field(default="", description="What comes in its place. Empty removes it")
    match: Literal["part", "whole", "pattern"] = Field(
        default="part", description="Find it anywhere in a value, only as a whole value, or as a regular expression"
    )
    ignore_case: bool = Field(default=False, description="Capital and small letters are the same")


class Replace(BaseColumnsOp):
    replace: Replacing = Field(description="Finds a text and puts another one in its place")

    def change(self, column: Any, kit: Kit) -> Any:
        spec = self.replace
        if spec.match == "part" and not spec.ignore_case:
            return column.str.replace_all(spec.find, spec.to, literal=True)
        pattern = spec.find if spec.match == "pattern" else re.escape(spec.find)
        pattern = f"^{pattern}$" if spec.match == "whole" else pattern
        # In a pattern, $1 stands for the first group. Anywhere else it is only a text.
        to = spec.to if spec.match == "pattern" else spec.to.replace("$", "$$")
        return column.str.replace_all(f"(?i){pattern}" if spec.ignore_case else pattern, to)
