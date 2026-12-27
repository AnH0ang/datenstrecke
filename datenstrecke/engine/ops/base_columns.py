from abc import ABC, abstractmethod
from typing import Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import unset
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.ops.pick import Chosen


class BaseChange(BaseSpec):
    columns: Chosen = Field(description="The columns to change")
    suffix: str = Field(
        default="", exclude_if=unset, description="Keeps the columns and adds new ones, whose names end with this"
    )


class BaseColumnsOp(BaseBuiltOp, ABC):
    """An op that changes several columns in the same way."""

    @abstractmethod
    def change(self, column: Any, kit: Kit) -> Any:
        """The new value of a column. The expression stands for every column at once."""

    def build(self, kit: Kit) -> Any:
        spec: BaseChange = getattr(self, self.tag())
        changed = self.change(kit.each(spec.columns), kit)
        return kit.lf.with_columns(changed.name.suffix(spec.suffix) if spec.suffix else changed)
