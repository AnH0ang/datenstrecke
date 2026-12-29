from pydantic import Field

from datenstrecke.core.family import BaseSpec, unset
from datenstrecke.reports.items import BaseItem


class Report(BaseSpec):
    """One file in `reports`: a page to read."""

    title: str = Field(min_length=1, description="What the page is called")
    description: str = Field(default="", description="One or two sentences below the title")
    viewers: bool = Field(
        default=False,
        description="Also shows its numbers in prod to people who may not see rows, such as viewers",
    )
    send_to: list[str] = Field(
        default=[],
        exclude_if=unset,
        description="E-mail channels that get the report with its numbers when a build in prod has renewed its data",
    )
    items: list[BaseItem] = Field(default=[], description="What it shows, in this order")
