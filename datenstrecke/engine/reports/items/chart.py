from typing import Literal

from datenstrecke.engine.explorations.chart import Chart
from datenstrecke.engine.explorations.drawing import Drawing
from datenstrecke.engine.reports.items.base_data import BaseDataItem


class ChartItem(Drawing, BaseDataItem):
    """A chart, or one key figure."""

    type: Literal["chart"] = "chart"

    def exploration(self) -> Chart:
        return Chart(**self.source, **{name: getattr(self, name) for name in Drawing.model_fields})
