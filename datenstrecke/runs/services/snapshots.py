from datetime import datetime, timedelta

import structlog
from django.utils import timezone

from datenstrecke.integrations import temporal
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import NodeExecution, Run, Snapshot

logger = structlog.get_logger(__name__)


def snapshots_record(*, run: Run, datasets: list[str], fingerprint: str) -> list[Snapshot]:
    """The snapshots that a step left in the store, as rows that lists can read."""
    store, found = store_open(run.project.folder), []
    for dataset in datasets:
        manifest = store.manifest_get(dataset, fingerprint)
        if manifest is None:
            continue
        values = {
            "kind": manifest.kind,
            "rows": manifest.rows,
            "size": manifest.output.size if manifest.output else 0,
            "built_at": manifest.created_at,
            "manifest": manifest.model_dump(mode="json"),
        }
        snapshot, _ = Snapshot.objects.update_or_create(
            project=run.project,
            node=dataset,
            fingerprint=fingerprint,
            defaults=values,
            create_defaults={**values, "commit": run.commit, "environment": run.environment, "run": run},
        )
        found.append(snapshot)
    return found


def retention_schedule() -> None:
    temporal.schedule_set("retention", workflow="retention", args=[], cron="17 3 * * *", timezone="UTC", paused=False)


def snapshots_collect(*, project: Project, now: datetime | None = None) -> int:
    """Delete snapshots that no pointer, no active run and no retention rule needs."""
    border = (now or timezone.now()) - timedelta(days=project.keep_days)
    current = set(project.pointers.values_list("snapshot_id", flat=True))
    active = NodeExecution.objects.filter(run__project=project, run__status__in=Run.ACTIVE)
    in_use = {(dataset, execution.fingerprint) for execution in active for dataset in execution.outputs}
    # A model reads its training data again for drift checks.
    models = project.snapshots.filter(id__in=current, kind=Snapshot.Kind.MODEL)
    in_use |= {tuple(model.manifest["model"]["trained_on"].split("@")) for model in models}
    # Another project reads the same snapshot from the first step of a run to the last one.
    elsewhere = Run.objects.filter(status__in=Run.ACTIVE).exclude(project=project).values_list("plan", flat=True)
    read = [item for plan in elsewhere if plan for item in plan.get("shared", {}).items()]
    in_use |= {(path.split("/")[1], found) for path, found in read if path.split("/")[0] == project.slug}
    store, deleted = store_open(project.folder), 0
    for node, environment in project.snapshots.values_list("node", "environment").distinct():
        snapshots = project.snapshots.filter(node=node, environment=environment).order_by("-built_at")
        for snapshot in snapshots[project.keep_snapshots :]:
            used = snapshot.id in current or (node, snapshot.fingerprint) in in_use
            if not used and snapshot.built_at <= border:
                snapshot.delete()
                store.delete(store.folder(node, snapshot.fingerprint))
                deleted += 1
    if deleted:
        logger.info("snapshots deleted", project=project.slug, deleted=deleted)
    return deleted
