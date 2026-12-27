import time
from typing import Annotated, Any, Literal

from pydantic import Field

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import MAIN, Branch, Params, RunDate, Server, Targets, environment_of

Run = Annotated[str, Field(description="The id of a run")]
Status = Literal["queued", "running", "succeeded", "failed", "cancelled"]

RUN = (
    "id",
    "status",
    "error",
    "targets",
    "params",
    "run_date",
    "commit",
    "trigger",
    "starter",
    "created_at",
    "duration",
)
STEP = ("node", "type", "outputs", "action", "reason", "status", "attempts", "rows", "error", "duration")


def run_create(
    api: Server,
    branch: Branch,
    targets: Targets = [],
    include: Annotated[
        list[str],
        Field(
            description="Transforms to run as well that otherwise run only on request, such as the training of a model"
        ),
    ] = [],
    force: Annotated[bool, Field(description="Build the targets even if they are current")] = False,
    params: Params = {},
    run_date: RunDate = None,
) -> dict[str, Any]:
    """Start a build on a branch, then follow it with run_get. Build `main` only when the user asked for it.

    A build writes the datasets that have a place in a connection to that place.
    """
    body = {"targets": targets, "include": include, "force": force, "params": params, "run_date": run_date}
    return picked(api.post("build", body=body, env=environment_of(branch)), *RUN)


def run_list(
    api: Server,
    branch: Branch = MAIN,
    status: Annotated[list[Status], Field(description="Empty stands for any")] = [],
    node: Annotated[str, Field(description="Only runs with this transform or dataset")] = "",
    limit: Annotated[int, Field(ge=1, le=100)] = 10,
) -> dict[str, Any]:
    """The newest runs of a branch."""
    query = {"status": ",".join(status), "node": node, "limit": limit}
    runs = api.get("runs", env=environment_of(branch), **query)["results"]
    return {"runs": [picked(run, *RUN, "node_count", "node_done") for run in runs]}


def run_get(
    api: Server,
    run: Run,
    branch: Branch,
    wait: Annotated[int, Field(ge=0, le=50, description="Seconds to wait for the end of the run before answering")] = 0,
) -> dict[str, Any]:
    """A run with its steps, the checks that did not pass, and its approvals. Use `wait` instead of asking repeatedly.

    A waiting approval holds the run until a person decides in the Studio. Tell the user about it.
    """
    until = time.monotonic() + wait
    while True:
        found = api.get("runs", run, env=environment_of(branch))
        held = any(approval["status"] == "waiting" for approval in found["approvals"])
        left = until - time.monotonic()
        if found["status"] not in ("queued", "running") or held or left <= 0:
            break
        time.sleep(min(left, 2))
    return {
        **picked(found, *RUN),
        "steps": [picked(step, *STEP) for step in found["nodes"]],
        "checks": [
            picked(check, "node", "index", "label", "severity", "status", "detail")
            for check in found["checks"]
            if check["status"] != "passed"
        ],
        "approvals": [picked(approval, "node", "status", "comment", "decided_by") for approval in found["approvals"]],
    }


def log_get(
    api: Server,
    run: Run,
    branch: Branch,
    node: Annotated[str, Field(description="A step of the run")],
    after: Annotated[int, Field(ge=0, description="The cursor of an earlier answer, to get only what is new")] = 0,
) -> dict[str, Any]:
    """The log of one step of a run, with the reason if it failed. A long log is cut to its last 20,000 characters."""
    log = api.get("runs", run, "logs", node=node, after=after, env=environment_of(branch))
    return {"text": log["text"][-20_000:], "cut": len(log["text"]) > 20_000, "cursor": log["cursor"]}


def run_cancel(api: Server, run: Run, branch: Branch) -> dict[str, Any]:
    """Stop a run. The steps that are finished keep their results."""
    return picked(api.post("runs", run, "cancel", env=environment_of(branch)), *RUN)
