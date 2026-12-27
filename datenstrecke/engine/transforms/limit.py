from typing import Any, ClassVar, Literal, override

from pydantic import Field, NonNegativeInt

from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class LimitTransform(BaseSingleTransform):
    """Keeps the first rows, in the order that they have in the input."""

    blamed: ClassVar[str] = "rows"

    type: Literal["limit"] = "limit"
    rows: NonNegativeInt = Field(description="Number of rows to keep from the top")

    @override
    def settings(self) -> Any:
        return self.rows
