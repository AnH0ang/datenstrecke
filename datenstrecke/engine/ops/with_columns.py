from typing import Annotated

from pydantic import Field

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.base_computed import BaseComputedOp


class WithColumns(BaseComputedOp):
    with_columns: Annotated[
        dict[str, str], Field(min_length=1, description="Name to expression. Adds or replaces columns")
    ]

    def computed(self, context: Context) -> dict[str, str]:
        return {name: context.render(sql) for name, sql in self.with_columns.items()}

    def expressions(self) -> dict[str, str]:
        return self.with_columns
