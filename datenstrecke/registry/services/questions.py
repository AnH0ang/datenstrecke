"""Questions about a version that need the model itself. The interactive pool answers them."""

from typing import Any

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services import task_run
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import Snapshot


def snapshot_ask(*, project: Project, environment: str, snapshot: Snapshot, type: str, **values: Any) -> dict[str, Any]:
    """`type` names a class in `engine/questions`, and `values` are its fields."""
    question = {"type": type, "node": snapshot.node, "fingerprint": snapshot.fingerprint, **values}
    return task_run(project=project, environment=environment, task="ask", question=question)


def counterfactuals_search(
    *,
    project: Project,
    environment: str,
    snapshot: Snapshot,
    outcome: str | None,
    min: float | None,
    max: float | None,
    **values: Any,
) -> dict[str, Any]:
    """The smallest changes of a row that lead to an outcome, or into a range."""
    wish = {"outcome": outcome, "min": min, "max": max}
    if all(value is None for value in wish.values()):
        raise ApplicationError("Say what is wanted: an outcome, or min or max", code="no_wish")
    values = {**wish, **values}
    return snapshot_ask(project=project, environment=environment, snapshot=snapshot, type="counterfactual", **values)
