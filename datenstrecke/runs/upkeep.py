"""What keeps an installation in order: pools, retention and warm environments."""

import uuid
from datetime import datetime, timedelta

import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.templates import template_files
from datenstrecke.integrations import temporal
from datenstrecke.integrations.runtime import environment_ensure
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import NodeExecution, Pool, Run

logger = structlog.get_logger(__name__)

BUILT_IN_POOLS = {temporal.DEFAULT: "Builds", temporal.INTERACTIVE: "Previews, checks and notebooks"}


def pools_setup() -> None:
    for name, description in BUILT_IN_POOLS.items():
        Pool.objects.get_or_create(name=name, defaults={"description": description})


@transaction.atomic
def pool_set(*, name: str, description: str) -> Pool:
    pool = Pool.objects.filter(name=name).first() or Pool(name=name)
    pool.description = description
    pool.full_clean()
    pool.save()
    return pool


def pool_delete(*, pool: Pool) -> None:
    if pool.name in BUILT_IN_POOLS:
        raise ApplicationError("Every installation needs this pool", code="built_in_pool")
    pool.delete()


def retention_schedule() -> None:
    temporal.schedule_set("retention", workflow="retention", args=[], cron="17 3 * * *", timezone="UTC", paused=False)


def snapshots_collect(*, project: Project, now: datetime | None = None) -> int:
    """Delete snapshots that no pointer, no active run and no retention rule needs."""
    border = (now or timezone.now()) - timedelta(days=project.keep_days)
    current = set(project.pointers.values_list("snapshot_id", flat=True))
    active = NodeExecution.objects.filter(run__project=project, run__status__in=Run.ACTIVE)
    in_use = {(dataset, execution.fingerprint) for execution in active for dataset in execution.outputs}
    # A model reads its training data again for drift checks.
    models = project.snapshots.filter(id__in=current, kind="model")
    in_use |= {tuple(model.manifest["model"]["trained_on"].split("@")) for model in models}
    store, deleted = store_open(project.slug), 0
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


def environments_warm() -> None:
    """Install the environment of the templates, so that a new project starts at once."""
    folder = settings.ENVIRONMENTS_DIR / "templates" / uuid.uuid4().hex[:8]
    folder.mkdir(parents=True, exist_ok=True)
    files = template_files("empty", "churn", source=str(settings.PACKAGE_DIR))
    for name in ("pyproject.toml", "uv.lock"):
        (folder / name).write_text(files[name])
    try:
        environment_ensure(folder)
        logger.info("template environment is ready")
    except ApplicationError as error:
        logger.warning("template environment was not installed", error=str(error))
