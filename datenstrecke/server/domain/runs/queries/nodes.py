"""What an environment holds for every dataset and transform."""

from typing import Any

from sqlalchemy import func, select, true
from sqlalchemy.dialects.postgresql import array

from datenstrecke.engine.project import Project as Definition
from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.runs.queries.checks import checks_latest
from datenstrecke.server.domain.runs.schemas import CheckResult, CheckSummary, NodeState, Snapshot


async def executions_latest(session: Session, project: m.Project, environment: str, steps: list[str]) -> dict[str, Any]:
    """The newest execution of every step that did something, or tried to."""
    if not steps:
        return {}
    step = func.unnest(array(steps)).table_valued("node").render_derived(name="step")
    newest = (
        select(m.NodeExecution.status, m.NodeExecution.error, m.NodeExecution.run_id, m.NodeExecution.duration)
        .join(m.Run, m.Run.id == m.NodeExecution.run_id)
        .where(
            m.NodeExecution.node == step.c.node,
            m.NodeExecution.status.not_in(m.IDLE),
            m.Run.project_id == project.id,
            m.Run.environment == environment,
        )
        .order_by(m.NodeExecution.created_at.desc())
        .limit(1)
        .lateral()
    )
    return {row.node: row for row in await session.execute(select(step.c.node, newest).join(newest, true()))}


async def snapshots_current(session: Session, project: m.Project, environment: str) -> dict[str, m.Snapshot]:
    """Dataset to its current snapshot, without the manifest."""
    found = await session.scalars(
        select(m.Snapshot)
        .join(m.Pointer, m.Pointer.snapshot_id == m.Snapshot.id)
        .where(m.Pointer.project_id == project.id, m.Pointer.environment == environment)
    )
    return {snapshot.node: snapshot for snapshot in found}


def check_summary(checks: list[CheckResult]) -> CheckSummary:
    if not checks:
        return "none"
    if any(check.status == "failed" and check.severity == "error" for check in checks):
        return "failed"
    if any(check.status == "waiting" for check in checks):
        return "waiting"
    return "warned" if any(check.status == "failed" for check in checks) else "passed"


async def node_states(
    session: Session, project: m.Project, environment: str, definition: Definition
) -> list[NodeState]:
    snapshots = await snapshots_current(session, project, environment)
    checks = await checks_latest(session, project, environment)
    transforms = {name: entry for name, entry in definition.entries.items() if entry.section == "transforms"}
    steps = list({*map(definition.step_of, definition.datasets), *transforms})
    last = await executions_latest(session, project, environment, steps)

    def ended(step: str) -> dict[str, Any]:
        """How the last execution of a step went."""
        if (run := last.get(step)) is None:
            return {}
        return {
            "last_status": run.status,
            "last_error": run.error,
            "last_run": str(run.run_id),
            "last_duration": run.duration,
        }

    states = []
    for name, dataset in definition.datasets.items():
        snapshot, step, results = snapshots.get(name), definition.step_of(name), checks.get(name, [])
        states.append(
            NodeState(
                node=name,
                role="dataset",
                flow=definition.file_of(name),
                type=definition.type_of(step),
                kind=snapshot.kind if snapshot else definition.kinds[name],
                description=dataset.description,
                transform=step if step != name else "",
                connection=dataset.connection or "",
                snapshot=Snapshot.of(snapshot) if snapshot else None,
                check_status=check_summary(results),
                checks=results,
                columns=snapshot.summary["columns"] if snapshot else [],
                metrics=snapshot.metrics if snapshot else {},
                version=snapshot.summary["version"] if snapshot else "",
                **ended(step),
            )
        )
    for name, entry in transforms.items():
        transform = definition.transforms.get(name)
        states.append(
            NodeState(
                node=name,
                role="transform",
                flow=entry.file,
                type=transform.type if transform else "",
                kind="",
                description=transform.description if transform else "",
                outputs=definition.outputs(name) if transform else [],
                **ended(name),
            )
        )
    return states
