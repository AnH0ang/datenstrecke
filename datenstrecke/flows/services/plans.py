from datetime import date
from typing import Any

from django.utils import timezone

from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors.projects import environment_commit
from datenstrecke.runs.selectors.runs import durations_usual
from datenstrecke.runs.selectors.snapshots import snapshots_find


def plan_create(
    *,
    project: Project,
    environment: str,
    ref: str = "",
    targets: list[str],
    force: bool,
    params: dict[str, Any],
    run_date: date | None,
) -> dict[str, Any]:
    """The plan of a build that does not run, with how long steps usually take and who has the snapshots they reuse."""
    commit = ref or environment_commit(project=project, environment=environment)
    plan = task_run(
        project=project,
        environment=environment,
        commit=commit,
        task="plan",
        targets=targets,
        force=force,
        params=params,
        run_date=(run_date or timezone.localdate()).isoformat(),
    )
    nodes = [step["node"] for step in plan["steps"]]
    usual = durations_usual(project=project, nodes=nodes, environment=environment)
    reused = {
        dataset: step["fingerprint"]
        for step in plan["steps"]
        if step["action"] == "reuse"
        for dataset in step["stored"]
    }
    found = snapshots_find(project=project, environment=environment, fingerprints=reused)
    steps = [
        {
            **step,
            "usual_duration": usual.get(step["node"]),
            "found_in": next((found[dataset] for dataset in step["stored"] if dataset in found), ""),
        }
        for step in plan["steps"]
    ]
    return {**plan, "steps": steps}
