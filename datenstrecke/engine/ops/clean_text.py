from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Cleaning(BaseChange):
    trim: bool = Field(default=True, description="Removes blanks at the start and the end")
    single_spaces: bool = Field(default=False, description="Turns several blanks in a row into one")
    accents: Literal["keep", "remove"] = Field(default="keep", description="Whether é stays or becomes e")
    case: Literal["keep", "lower", "upper", "title"] = Field(default="keep", description="Capital or small letters")
    empty: Literal["keep", "null"] = Field(default="keep", description="Whether an empty text stays or becomes null")


class CleanText(BaseColumnsOp):
    clean_text: Cleaning = Field(description="Trims texts and changes their case")

    def change(self, column: Any, kit: Kit) -> Any:
        spec = self.clean_text
        if spec.trim:
            column = column.str.strip_chars()
        if spec.single_spaces:
            column = column.str.replace_all(r"\s+", " ")
        if spec.accents == "remove":
            column = column.str.normalize("NFKD").str.replace_all(r"\p{M}", "")
        if spec.case != "keep":
            column = getattr(column.str, f"to_{spec.case}case")()
        return column.replace("", None) if spec.empty == "null" else column
