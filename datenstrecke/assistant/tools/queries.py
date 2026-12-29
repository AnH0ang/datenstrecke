from pydantic import Field

from datenstrecke.assistant.tools.base import BaseTool


class QueryRun(BaseTool):
    """Answer a question about the data with one SELECT in Polars SQL. Every dataset is a table with its name.

    It reads whole datasets as they were built on the branch that is open, without edits that are not saved. Let the
    query count, group and sort instead of reading many rows. The person sees the query, its datasets and its rows
    below this step, so don't repeat them as a table. If you may not see rows, nothing runs and you get no result: the
    person runs the query with a click. Then say what it works out, and no number.
    """

    query: str
    rows: int = Field(default=20, ge=1, le=50)
