from typing import ClassVar

from pydantic import Field

from datenstrecke.assistant.tools.base import BaseTool


class DatasetGet(BaseTool):
    """The columns of a dataset with their types, and statistics if it was built."""

    name: str


class PreviewCreate(BaseTool):
    """The first rows of a dataset, or of what a transform would write, with the edits that are not saved yet.

    The rows are computed from a sample, so sums and counts in them can differ from those of a build.
    """

    shows_rows: ClassVar[bool] = True

    node: str
    rows: int = Field(default=10, ge=1, le=50)


class ConnectionList(BaseTool):
    """The connections that datasets can be read from, such as databases, buckets and web services.

    `project` holds uploads.
    """


class ConnectionBrowse(BaseTool):
    """Files and tables of a connection, to find what a new dataset should read."""

    connection: str
    prefix: str = Field(default="", description="A folder, or the start of the name of a table")
