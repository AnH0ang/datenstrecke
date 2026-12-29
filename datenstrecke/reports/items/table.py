from typing import Literal

from datenstrecke.explorations.types.listing import Listing
from datenstrecke.explorations.types.table import Table
from datenstrecke.reports.items.base_data import BaseDataItem


class TableItem(Listing, BaseDataItem):
    """The first rows of a dataset or of a query, with what they add up to."""

    type: Literal["table"] = "table"

    def exploration(self) -> Table:
        return Table(**self.source, **{name: getattr(self, name) for name in Listing.model_fields})
