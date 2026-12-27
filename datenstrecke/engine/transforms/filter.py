from typing import Any, ClassVar, Literal, override

from pydantic import Field

from datenstrecke.engine.ops.fields import Condition
from datenstrecke.engine.transforms.base_single import BaseSingleTransform


class FilterTransform(BaseSingleTransform):
    """Keeps the rows that meet a condition. The others can go to an output of their own."""

    blamed: ClassVar[str] = "where"
    spare: ClassVar[tuple[str, ...]] = ("rest",)

    type: Literal["filter"] = "filter"
    where: Condition = Field(description="Keeps the rows for which this is true")

    @override
    def settings(self) -> Any:
        return {"where": self.where, "rest": "rest"} if self.wanted() else self.where
