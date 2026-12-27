from typing import Annotated, Any

from pydantic import Field

from datenstrecke.mcp.answers import STATISTICS, picked
from datenstrecke.mcp.arguments import MAIN, Branch, Server, environment_of

SNAPSHOT = ("fingerprint", "rows", "size", "commit", "run", "built_at")
CHECK = ("index", "label", "severity", "status", "detail", "value")


def dataset_list(api: Server, branch: Branch = MAIN) -> dict[str, Any]:
    """What a branch holds for every dataset: when it was built, its rows, its metrics, its checks, its last error."""
    fields = ("node", "flow", "kind", "description", "transform", "connection", "metrics", "check_status")
    nodes = api.get("nodes", env=environment_of(branch))["nodes"]
    datasets = [
        {
            **picked(node, *fields, "last_status", "last_error", "last_run"),
            **picked(node["snapshot"] or {"rows": None, "built_at": None}, "rows", "built_at"),
        }
        for node in nodes
        if node["role"] == "dataset"
    ]
    return {"datasets": datasets}


def dataset_get(api: Server, dataset: str, branch: Branch = MAIN) -> dict[str, Any]:
    """One dataset: its columns with statistics, its checks, its lineage and its last ten snapshots.

    `target` is the label of a model that is trained on it, directly or further down.
    """
    found = api.get("nodes", dataset, env=environment_of(branch))
    state = found["state"]
    return {
        **picked(state, "node", "flow", "type", "kind", "description", "transform", "metrics", "version"),
        **picked(state, "last_status", "last_error", "last_run"),
        **picked(found, "described", "upstream", "downstream", "place", "target"),
        "checks": [picked(check, *CHECK) for check in state["checks"]],
        "columns": [picked(column, *STATISTICS) for column in found["columns"]],
        "history": [picked(snapshot, *SNAPSHOT) for snapshot in found["history"][:10]],
    }


def connection_list(api: Server) -> dict[str, Any]:
    """The places outside of the project that datasets are read from and written to, without their secrets.

    A connection has one binding for `main` (kind prod) and one for all other branches (kind dev).
    """
    connections = [
        {
            **picked(connection, "name", "description", "used_by"),
            "bindings": [picked(binding, "kind", "type", "config", "test_error") for binding in connection["bindings"]],
        }
        for connection in api.get("connections")["connections"]
    ]
    return {"connections": connections}


def connection_browse(
    api: Server,
    connection: str,
    branch: Branch,
    prefix: Annotated[str, Field(description="A folder, or the start of a table name")] = "",
) -> dict[str, Any]:
    """The files or tables of a connection, to find the `path` or `table` for a new dataset."""
    entries = api.get("connections", connection, "browse", prefix=prefix, env=environment_of(branch))["entries"]
    return {"entries": [picked(entry, "path", "kind", "size") for entry in entries]}
