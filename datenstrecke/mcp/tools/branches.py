from difflib import unified_diff
from typing import Annotated, Any

from pydantic import Field

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import MAIN, Branch, Server


def branch_create(
    api: Server,
    name: Annotated[str, Field(description="Such as fix-churn-join")],
    start: Annotated[str, Field(description="The branch it starts from")] = MAIN,
) -> dict[str, Any]:
    """Create a branch to work on. It has data of its own, which starts out as that of the branch it comes from."""
    return api.post("branches", "create", body={"name": name, "start": start})


def branch_update(
    api: Server,
    branch: Branch,
    resolutions: Annotated[
        dict[str, str], Field(description="The final text of each file that had a conflict, by path")
    ] = {},
) -> dict[str, Any]:
    """Merge the newest `main` into a branch. If there are conflicts, change_get shows them, for the resolutions."""
    return api.post("branches", "update", body={"branch": branch, "resolutions": resolutions})


def change_get(api: Server, branch: Branch) -> dict[str, Any]:
    """What a branch would bring to `main`: a diff of each file, the changed nodes, and the conflicts.

    `review` is there if somebody without a commit on the branch has to approve it before it can be published.
    """
    change = api.get("change", branch=branch)
    diffs = {
        file["path"]: "\n".join(
            unified_diff(
                (file["before"] or "").splitlines(), (file["after"] or "").splitlines(), MAIN, branch, "", "", 3, ""
            )
        )
        for file in change["files"]
    }
    nodes = [picked(node, "node", "role", "flow", "type", "status") for node in change["nodes"]]
    review = {"review": change["review"]} if change["review"]["required"] else {}
    return {**picked(change, "ahead", "behind", "conflicts", "request"), **review, "diffs": diffs, "nodes": nodes}


def merge_request_set(
    api: Server, branch: Branch, title: Annotated[str, Field(max_length=200)], description: str = ""
) -> dict[str, Any]:
    """Describe what a branch changes, for the person who reviews and publishes it."""
    return api.post("merge-request", body={"branch": branch, "title": title, "description": description})


def branch_publish(
    api: Server,
    branch: Branch,
    build: Annotated[bool, Field(description="Build everything that is stale on `main` afterwards")] = False,
) -> dict[str, Any]:
    """Merge a branch into `main`, which is production. Call this only when the user asked for it.

    The server first checks the branch with the settings of production and runs its flow tests. It refuses a branch
    that takes a column away from a certified dataset, until somebody else has approved it in the Studio. `missing` are
    projects that the files share a dataset with or read one from, and that do not exist: tell the user about them.
    """
    return api.post("merges", body={"branch": branch, "build": build})
