from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.reports.items import BaseItem


class Report(BaseSpec):
    """One file in `reports`: a page to read."""

    title: str = Field(min_length=1, description="What the page is called")
    description: str = Field(default="", description="One or two sentences below the title")
    viewers: bool = Field(
        default=False,
        description="Also shows its numbers in prod to people who may not see rows, such as viewers",
    )
    items: list[BaseItem] = Field(default=[], description="What it shows, in this order")
