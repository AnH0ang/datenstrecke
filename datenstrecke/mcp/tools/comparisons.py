from typing import Annotated, Any

from pydantic import Field

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import Branch, Server, environment_of

FIGURES = ("type", "nulls", "distinct", "min", "max", "mean", "std", "median")
MOST = 50
"""Columns in one answer. A model has to read all of them."""


def data_change_list(api: Server, branch: Branch) -> dict[str, Any]:
    """The tables that hold something else on a branch than on `main`, with their rows and the columns that differ.

    Only what the branch has built counts, so build it first. comparison_create then says which rows are different. A
    table without `rows_before` is new. In `columns`, an empty type is a column that is not there.
    """
    changes = api.get("changes", "data", env=environment_of(branch))["changes"]
    return {
        "changes": [
            {
                "dataset": change["node"],
                **({"rows_before": change["before"]["rows"]} if change["before"] else {}),
                "rows": change["after"]["rows"],
                "built_at": change["after"]["built_at"],
                **picked(change, "columns"),
            }
            for change in changes
        ]
    }


def comparison_create(
    api: Server,
    dataset: str,
    branch: Branch,
    keys: Annotated[
        list[str] | None, Field(description="The columns that name a row. Left out, the server looks for them")
    ] = None,
    tolerance: Annotated[float, Field(ge=0, description="How far apart decimal numbers may be and still be equal")] = 0,
) -> dict[str, Any]:
    """What a branch does to a table, against `main`: rows added, removed and changed, and every column that differs.

    It reads both snapshots whole. Without `compared`, nothing names a row: give `keys` to compare the rows as well.
    A column has the number of rows in which it `differs`, and those of its statistics that are not the same.
    """
    environment = environment_of(branch)
    changes = api.get("changes", "data", env=environment)["changes"]
    change = next((item for item in changes if item["node"] == dataset), None)
    if change is None:
        return {"dataset": dataset, "same": True, "reason": reason_same(api, dataset, environment)}
    if change["before"] is None:
        return {"dataset": dataset, "new": True, "rows": change["after"]["rows"]}
    before, after = change["before"]["fingerprint"], change["after"]["fingerprint"]
    body = {"before": before, "after": after, "against": "prod", "keys": keys, "tolerance": tolerance}
    found = api.post("nodes", dataset, "comparison", body=body, env=environment)
    names = found["rows"]["keys"] if found["rows"] else []
    columns = [column_brief(column) for column in found["columns"] if column_differs(column, names)]
    # Columns that are new, gone or of another type say the most, and then those that differ in the most rows.
    columns.sort(key=lambda column: ("change" not in column, -column.get("differs", 0)))
    return {
        "dataset": dataset,
        "rows_before": found["before"],
        "rows": found["after"],
        **({"compared": found["rows"]} if found["rows"] else {}),
        "columns": columns[:MOST],
        "columns_left_out": max(len(columns) - MOST, 0),
        "columns_the_same": len(found["columns"]) - len(columns),
    }


def reason_same(api: Server, dataset: str, environment: str) -> str:
    """Why there is nothing to compare. An unknown dataset is an error of the API."""
    state = api.get("nodes", dataset, env=environment)["state"]
    if state["snapshot"] is None:
        return "The branch holds no snapshot of it. Build it, unless it is read in place"
    if state["kind"] != "table":
        return f"It is no table but {state['kind']}. Only the rows of tables are compared"
    return "The branch and main hold the same snapshot"


def column_differs(column: dict[str, Any], keys: list[str]) -> bool:
    """As on the page Changes: where values are not compared, the statistics have to tell."""
    before, after, differ = column["before"], column["after"], column["differ"]
    if not before or not after or before["type"] != after["type"] or differ:
        return True
    return differ is None and column["name"] not in keys and any(before[name] != after[name] for name in FIGURES)


def column_brief(column: dict[str, Any]) -> dict[str, Any]:
    before, after = column["before"], column["after"]
    if not before or not after:
        change = "gone" if before else "new"
        return {"name": column["name"], "change": change, "statistics": picked(before or after, *FIGURES)}
    other = [name for name in FIGURES if before[name] != after[name]]
    return {
        "name": column["name"],
        **({"change": "another type"} if before["type"] != after["type"] else {}),
        **({"differs": column["differ"]} if column["differ"] is not None else {}),
        "before": {name: before[name] for name in other},
        "after": {name: after[name] for name in other},
    }
