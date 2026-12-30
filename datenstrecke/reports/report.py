from pydantic import Field

from datenstrecke.core.family import BaseSpec, unset
from datenstrecke.reports.items import BaseItem


class ReportFilter(BaseSpec):
    """A column by which readers narrow down what the page shows. Nothing changes in the file when they do."""

    column: str = Field(min_length=1, description="The column. It counts for every item that has it")
    label: str = Field(default="", description="What the filter is called, when that is not the name of the column")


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
    filters: list[ReportFilter] = Field(
        default=[],
        exclude_if=unset,
        description="What readers can filter the page by. Everybody who sees its numbers sees the values of the column",
    )
    items: list[BaseItem] = Field(default=[], description="What it shows, in this order")
