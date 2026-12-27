"""The rows that a server keeps about builds."""

from datetime import timedelta

from django.utils import timezone

from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.workspace import Workspace
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import CheckResult, NodeExecution, Pointer, Run, Snapshot
from datenstrecke.users.models import User


def history_make(*, project: Project, environment: str, workspace: Workspace, actor: User, runs: int) -> None:
    """Runs that each built every step of the workspace, with a snapshot and the checks of every dataset."""
    plan = plan_create(workspace, [])
    manifests = [
        manifest
        for step in plan.steps
        for output in step.stored
        if (manifest := workspace.store.manifest_get(output, step.fingerprint))
    ]
    results = [
        result for item in manifests for result in workspace.store.checks_get(item.node, item.fingerprint).values()
    ]
    contents = {manifest.node: manifest.model_dump(mode="json") for manifest in manifests}
    planned, now = plan.model_dump(mode="json"), timezone.now()
    snapshots: list[Snapshot] = []
    for number in range(runs):
        started = now - timedelta(hours=runs - number)
        times = {"started_at": started, "finished_at": started + timedelta(minutes=5)}
        run = Run.objects.create(
            project=project,
            environment=environment,
            commit="c" * 40,
            run_date=started.date(),
            status=Run.Status.SUCCEEDED,
            plan=planned,
            created_by=actor,
            **times,
        )
        # Every run has fingerprints of its own, as after a change at the top of the project.
        NodeExecution.objects.bulk_create(
            NodeExecution(
                run=run,
                node=step.node,
                type=step.type,
                outputs=step.outputs,
                position=position,
                action=NodeExecution.Action.BUILD if step.stored else NodeExecution.Action.INLINE,
                fingerprint=f"{step.fingerprint}-{number}",
                needs=step.needs,
                status=NodeExecution.Status.BUILT if step.stored else NodeExecution.Status.INLINED,
                **times,
            )
            for position, step in enumerate(plan.steps)
        )
        snapshots = Snapshot.objects.bulk_create(
            Snapshot(
                project=project,
                node=manifest.node,
                fingerprint=f"{manifest.fingerprint}-{number}",
                kind=manifest.kind,
                rows=manifest.rows,
                environment=environment,
                run=run,
                built_at=times["finished_at"],
                manifest=contents[manifest.node],
            )
            for manifest in manifests
        )
        CheckResult.objects.bulk_create(
            CheckResult(project=project, environment=environment, run=run, **result.model_dump()) for result in results
        )
    Pointer.objects.bulk_create(
        Pointer(
            project=project,
            environment=environment,
            node=snapshot.node,
            fingerprint=snapshot.fingerprint,
            snapshot=snapshot,
        )
        for snapshot in snapshots
    )
