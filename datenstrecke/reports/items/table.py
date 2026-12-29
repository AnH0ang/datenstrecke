from typing import Literal

from pydantic import Field

from datenstrecke.explorations.types.rows import Rows
from datenstrecke.reports.items.base_data import BaseDataItem


class TableItem(BaseDataItem):
    """The first rows of a dataset or of a query."""

    type: Literal["table"] = "table"
    rows: int = Field(default=20, ge=1, le=500, description="How many rows it shows at most")

    def exploration(self) -> Rows:
        return Rows(**self.source, rows=self.rows)
