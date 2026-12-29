from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from datenstrecke.mcp.answers import STATISTICS, picked, rows_read
from datenstrecke.mcp.arguments import MAIN, Branch, Server, environment_of


class Filter(BaseModel):
    column: str
    op: Literal["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]
    value: str = Field(default="", description="As text, also for a number or a date. Leave it out for null, not_null")


def row_list(
    api: Server,
    dataset: str,
    branch: Branch = MAIN,
    filters: Annotated[list[Filter], Field(description="A row has to fit all of them")] = [],
    sort: Annotated[str, Field(description="A column")] = "",
    descending: bool = False,
    offset: Annotated[int, Field(ge=0)] = 0,
    rows: Annotated[int, Field(ge=1, le=500)] = 20,
) -> dict[str, Any]:
    """Rows of a dataset, filtered and sorted over all of them. `total` is the number of rows that fit the filters."""
    body = {
        "filters": [item.model_dump() for item in filters],
        "sort": sort,
        "descending": descending,
        "offset": offset,
        "rows": rows,
    }
    query = {"env": environment_of(branch)}
    return rows_read(
        api.ask("POST", "projects", api.project, "nodes", dataset, "rows", query=query, body=body), "total"
    )


def query_run(
    api: Server,
    query: Annotated[str, Field(description="One SELECT in Polars SQL. Every dataset is a table with its name")],
    branch: Branch = MAIN,
    rows: Annotated[int, Field(ge=1, le=500)] = 50,
) -> dict[str, Any]:
    """Answer a question about the data with SQL over all datasets of a branch. It reads whole datasets, not samples.

    Let the query count, group and sort instead of reading many rows. `total` is the number of rows of its result.
    """
    body = {"query": query, "rows": rows}
    response = api.ask("POST", "projects", api.project, "queries", query={"env": environment_of(branch)}, body=body)
    return rows_read(response, "total")


def profile_get(api: Server, dataset: str, branch: Branch = MAIN) -> dict[str, Any]:
    """Statistics of every column, from all rows. For a dataset that was built, dataset_get has them already."""
    profile = api.get("nodes", dataset, "profile", env=environment_of(branch))
    return {"rows": profile["rows"], "columns": [picked(column, *STATISTICS) for column in profile["columns"]]}


def relation_list(
    api: Server,
    dataset: str,
    branch: Branch = MAIN,
    target: Annotated[str, Field(description="Compare only this column with all others")] = "",
) -> dict[str, Any]:
    """How strongly the columns of a dataset go together, the strongest pairs first, at most a hundred.

    0 is not at all, 1 or -1 completely. Use it to find features for a target, and columns that give the target away.
    """
    found = api.get("nodes", dataset, "relations", target=target, env=environment_of(branch))
    known = [relation for relation in found["relations"] if relation["value"] is not None]
    strongest = sorted(known, key=lambda relation: abs(relation["value"]), reverse=True)
    return {**picked(found, "skipped", "rows", "total"), "relations": strongest[:100]}
