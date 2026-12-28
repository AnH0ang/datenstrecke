from typing import Annotated, Any

from pydantic import Field

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import MAIN, Branch, Server, environment_of

VERSION = (
    *("version", "environments", "task", "target", "features", "estimators", "params", "trained_on"),
    *("metrics", "minimized"),
)

Fingerprint = Annotated[str, Field(description="Of the version, from model_get")]


def model_get(
    api: Server, model: Annotated[str, Field(description="A dataset of the kind model")], branch: Branch = MAIN
) -> dict[str, Any]:
    """The versions of a model with their metrics, their evaluations and the environments that use them.

    They are the same for every branch: name one that the token may read. The environment `prod` is that of `main`.
    `importance` holds the twenty heaviest features. Of the metrics in `minimized`, less is better.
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


def model_training_get(api: Server, model: str, fingerprint: Fingerprint, branch: Branch = MAIN) -> dict[str, Any]:
    """How a version came about: the candidates it was chosen from, the best ten trials of the search, and its metrics
    on each part of the rows that was held out and for each class.

    A clustering has its `clusters` and the `traits` that set them apart: one number per cluster, `inside` it, `outside`
    it, and how far they are `apart` in standard deviations. A model for `anomalies` has the score from which on a row
    is marked. One that forecasts has its backtests as `windows`, and its metrics by how many steps ahead a forecast is.
    """
    found = api.get("models", model, "training", fingerprint=fingerprint, env=environment_of(branch))
    trials = sorted(found["trials"], key=lambda trial: trial["value"], reverse=not found["minimize"])
    groups = found["clusters"] or {"clusters": [], "traits": []}
    learned = {
        "clusters": [picked(item, "name", "rows", "silhouette") for item in groups["clusters"]],
        "traits": groups["traits"][:20],
        "anomalies": picked(found["anomalies"] or {}, "rows", "limit"),
        "forecast": picked(
            found["forecast"] or {}, "time", "series", "every", "horizon", "gap", "season", "count", "windows", "steps"
        ),
    }
    candidate = ("name", "ensemble", "members", "metrics", "trials", "seconds")
    return {
        **picked(found, "metric", "minimize", "folds", "classes"),
        "leaderboard": [picked(entry, *candidate) for entry in found["leaderboard"]],
        "trials": len(trials),
        "best_trials": trials[:10],
        **picked(learned, *learned),
    }


def model_code_get(api: Server, model: str, fingerprint: Fingerprint, branch: Branch = MAIN) -> dict[str, Any]:
    """The training of a version as Python code, in a marimo notebook."""
    return api.get("models", model, "code", fingerprint=fingerprint, env=environment_of(branch))


def model_notebook_create(
    api: Server,
    model: str,
    fingerprint: Fingerprint,
    branch: Branch,
    name: Annotated[str, Field(pattern="^[a-z][a-z0-9_]*$", max_length=64, description="Of the new notebook")],
) -> dict[str, Any]:
    """Commit the training code of a version to a branch, as notebooks/NAME.py, for a person to go on from."""
    return api.post("models", model, "notebook", body={"branch": branch, "name": name, "fingerprint": fingerprint})


def model_pointer_move(
    api: Server,
    model: str,
    fingerprint: Fingerprint,
    branch: Branch,
) -> dict[str, Any]:
    """Make a version the current one on a branch, forward or back. Call this for `main` only when the user asked."""
    return api.post("models", model, "pointer", body={"fingerprint": fingerprint}, env=environment_of(branch))
