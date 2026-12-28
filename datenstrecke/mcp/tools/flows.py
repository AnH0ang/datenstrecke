from typing import Annotated, Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from datenstrecke.mcp.answers import STATISTICS, picked, rows_read
from datenstrecke.mcp.arguments import MAIN, Branch, Params, RunDate, Server, Targets, Texts, environment_of
from datenstrecke.mcp.tools.datasets import LABELS


class Sample(BaseModel):
    kind: Literal["first", "last", "random", "key", "filter"] = "first"
    by: str = Field(
        default="", description="For key: the column whose values stay complete, for joins and groups. For filter: SQL"
    )


Node = Annotated[str, Field(description="A dataset, or a query, sql or python transform")]
Output = Annotated[str, Field(description="For a transform with several outputs: the port to show")]
Ops = Annotated[int | None, Field(ge=0, description="For a query transform: stop after this many ops")]
Rows = Annotated[Sample, Field(description="Which 100,000 rows of each input to read")]


def schema_get(
    api: Server,
    subject: Literal["flow", "manifest", "check", "report"] = "flow",
    parts: Annotated[list[str], Field(description="Names from the overview, such as Query, Join and JoinWith")] = [],
) -> dict[str, Any]:
    """The JSON Schema of a flow file, the manifest datenstrecke.yaml, the checks of a dataset, or a file in reports/.

    Without parts it gives an overview, in which each part has its description or the fields that it needs. Read the
    parts you need before you write them. A `$ref` in a part names another part.
    """
    schema = api.ask("GET", "schema", f"{subject}.json").json()
    known = schema.pop("$defs")
    if unknown := set(parts) - set(known):
        raise ToolError(f"No part {', '.join(sorted(unknown))}. There are {', '.join(known)}")
    if parts:
        return {name: known[name] for name in parts}
    overview = {name: part.get("description") or ", ".join(part.get("required", [])) for name, part in known.items()}
    return {**schema, "parts": overview}


def graph_get(api: Server, branch: Branch = MAIN) -> dict[str, Any]:
    """All datasets and transforms on a branch, how they connect, and what is wrong with the files."""
    graph = api.get("graph", ref=branch)
    fields = ("node", "role", "flow", "type", "kind", "description", *LABELS, "group", "needs")
    return {**graph, "nodes": [picked(node, *fields) for node in graph["nodes"]]}


def check_run(api: Server, branch: Branch, files: Texts = {}) -> dict[str, Any]:
    """Validate a branch without reading its data. Run this after every edit.

    Gives the problems with their file and line, the columns and types of every dataset, and for every step whether
    the next build runs it, and why.
    """
    found = api.post("check", body={"overrides": files}, env=environment_of(branch))
    steps = {name: picked(step, "action", "reason") for name, step in found["steps"].items()}
    return {"diagnostics": found["diagnostics"], "schemas": found["schemas"], "steps": steps}


def preview_create(
    api: Server,
    node: Node,
    branch: Branch,
    files: Texts = {},
    output: Output = "",
    ops: Ops = None,
    sample: Rows = Sample(),
    violations: Annotated[
        int | None, Field(ge=0, description="Show the rows that break a check of the dataset, by its index from 0")
    ] = None,
    rows: Annotated[int, Field(ge=1, le=500)] = 20,
    params: Params = {},
) -> dict[str, Any]:
    """The first rows of a dataset, or of what a transform would write, without a build.

    When `sampled` is true, the rows were computed from 100,000 rows of each input, so sums and counts in them can
    differ from those of a build.
    """
    body = {
        "node": node,
        "overrides": files,
        "output": output,
        "ops": ops,
        "sample": sample.model_dump(),
        "violations": violations,
        "rows": rows,
        "params": params,
    }
    query = {"env": environment_of(branch)}
    response = api.ask("POST", "projects", api.project, "preview", query=query, body=body)
    return rows_read(response, "sampled", "total", "outputs", "output")


def profile_run(
    api: Server,
    node: Node,
    branch: Branch,
    files: Texts = {},
    output: Output = "",
    ops: Ops = None,
    sample: Rows = Sample(),
    params: Params = {},
) -> dict[str, Any]:
    """Statistics of the columns of a preview, and suggestions for the next ops, each with what was found in the column.

    Use it while you write a query transform. The `op` of a suggestion can go into its `ops` as it is.
    """
    body = {
        "node": node,
        "overrides": files,
        "output": output,
        "ops": ops,
        "sample": sample.model_dump(),
        "params": params,
    }
    profile = api.post("profile", body=body, env=environment_of(branch))
    columns = [picked(column, *STATISTICS, "suggestions") for column in profile["columns"]]
    return {"rows": profile["rows"], "columns": columns}


def plan_create(
    api: Server,
    branch: Branch,
    targets: Targets = [],
    force: Annotated[bool, Field(description="Build the targets even if they are current")] = False,
    params: Params = {},
    run_date: RunDate = None,
) -> dict[str, Any]:
    """What run_create would do with the same arguments, and why. Starts nothing."""
    body = {"targets": targets, "force": force, "params": params, "run_date": run_date}
    plan = api.post("plan", body=body, env=environment_of(branch))
    fields = ("node", "type", "outputs", "action", "reason", "usual_duration")
    return {**picked(plan, "run_date", "params", "targets"), "steps": [picked(step, *fields) for step in plan["steps"]]}


def test_run(api: Server, branch: Branch) -> dict[str, Any]:
    """Run the flow tests in tests/*.yaml on a branch. They compare transforms with fixtures and touch no data."""
    return api.post("tests", env=environment_of(branch))
