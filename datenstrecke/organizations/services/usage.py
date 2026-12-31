"""Writes down what an organisation uses. Only the server does that, and never a process of a project."""

import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import structlog
from django.db.models import Sum
from django.utils import timezone

from datenstrecke.organizations.models import Organization, UsageRecord
from datenstrecke.projects.models import Project

logger = structlog.get_logger(__name__)


def usage_add(
    *,
    project: Project,
    kind: str,
    detail: str = "",
    seconds: float = 0,
    memory: int | None = None,
    amount: int = 0,
    metered: bool = True,
    source: str = "",
) -> None:
    """Add a record. One with the same source is there already, and counts once."""
    record = UsageRecord(
        organization=project.organization,
        organization_slug=project.organization.slug,
        project=project.slug,
        kind=kind,
        detail=detail[:128],
        seconds=round(seconds, 3),
        memory=memory,
        amount=amount,
        metered=metered,
        source=source or uuid.uuid4().hex,
    )
    UsageRecord.objects.bulk_create([record], ignore_conflicts=True)


@contextmanager
def usage_timed(*, project: Project, kind: str, detail: str) -> Generator[None]:
    """Record how long something ran, also when it fails."""
    started = time.monotonic()
    try:
        yield
    finally:
        usage_add(project=project, kind=kind, detail=detail, seconds=time.monotonic() - started)


def folder_size(folder: Path) -> int:
    return sum(file.lstat().st_size for file in folder.rglob("*") if file.is_file() and not file.is_symlink())


def storage_measure() -> None:
    """Once a day: how much every project keeps, in snapshots and in files of its own."""
    day = timezone.localdate().isoformat()
    for organization in Organization.objects.all():
        for project in organization.projects.all():
            held = project.snapshots.aggregate(size=Sum("size", default=0))["size"] + folder_size(project.data_folder)
            source = f"storage:{project.id}:{day}"
            usage_add(project=project, kind=UsageRecord.Kind.STORAGE, amount=held, source=source)
    logger.info("storage measured")
