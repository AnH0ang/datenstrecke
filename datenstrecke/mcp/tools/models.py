from typing import Annotated, Any

from pydantic import Field

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import MAIN, Branch, Server, environment_of

VERSION = ("version", "environments", "task", "target", "features", "params", "trained_on", "metrics")


def model_get(
    api: Server, model: Annotated[str, Field(description="A dataset of the kind model")], branch: Branch = MAIN
) -> dict[str, Any]:
    """The versions of a model with their metrics, their evaluations and the environments that use them.

    They are the same for every branch: name one that the token may read. The environment `prod` is that of `main`.
    `importance` holds the twenty heaviest features.
    """
    versions = [
        {
            **picked(version, *VERSION),
            **picked(version["snapshot"], "fingerprint", "commit", "built_at"),
            "importance": version["importance"][:20],
            "failed_checks": [check["label"] for check in version["checks"] if check["status"] == "failed"],
            "evaluations": [picked(item, "node", "metrics", "built_at") for item in version["evaluations"]],
        }
        for version in api.get("models", model, env=environment_of(branch))["versions"]
    ]
    return {"model": model, "versions": versions}


def model_pointer_move(
    api: Server,
    model: str,
    fingerprint: Annotated[str, Field(description="Of the version, from model_get")],
    branch: Branch,
) -> dict[str, Any]:
    """Make a version the current one on a branch, forward or back. Call this for `main` only when the user asked."""
    return api.post("models", model, "pointer", body={"fingerprint": fingerprint}, env=environment_of(branch))
