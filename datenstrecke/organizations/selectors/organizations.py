from datetime import UTC, datetime
from typing import Any

from django.db.models import Count, Q, QuerySet, Sum
from django.utils import timezone

from datenstrecke.organizations.models import Organization, UsageRecord
from datenstrecke.runs.models import Snapshot

type Kinds = dict[str, float]

FIRST = "main"


def organization_default() -> Organization:
    """The first one. In the installation of a single company, everything is in it."""
    found = Organization.objects.order_by("created_at").first()
    return found or Organization.objects.create(slug=FIRST, name="Main")


def organization_list_counted(organizations: QuerySet[Organization]) -> QuerySet[Any]:
    return organizations.annotate(project_count=Count("projects", distinct=True))


def month_start(moment: datetime | None = None) -> datetime:
    return (moment or timezone.now()).astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_end(start: datetime) -> datetime:
    return start.replace(year=start.year + start.month // 12, month=start.month % 12 + 1)


def usage_in(*, organization: Organization, start: datetime) -> QuerySet[UsageRecord]:
    """What an organisation has used in the month that starts then."""
    return organization.usage.filter(created_at__gte=start, created_at__lt=month_end(start))


def compute_hours_used(*, organization: Organization) -> float:
    found = usage_in(organization=organization, start=month_start()).aggregate(seconds=Sum("seconds", default=0))
    return found["seconds"] / 3600


def model_tokens_used(*, organization: Organization) -> int:
    """Of the models that the installation provides. What a project pays itself has no limit here."""
    found = usage_in(organization=organization, start=month_start()).filter(kind=UsageRecord.Kind.TOKENS, metered=True)
    return found.aggregate(tokens=Sum("amount", default=0))["tokens"]


def storage_used(*, organization: Organization) -> int:
    """How many bytes its snapshots take now. Uploaded files are only in the daily records."""
    held = Snapshot.objects.filter(project__organization=organization).aggregate(size=Sum("size", default=0))
    return held["size"]


def usage_list(*, organization: Organization, start: datetime) -> list[dict[str, Any]]:
    """Per project: hours of each kind, tokens, and the most that was stored on a day."""
    kinds = UsageRecord.Kind
    hours = {
        f"{kind.value}_seconds": Sum("seconds", filter=Q(kind=kind), default=0)
        for kind in (kinds.STEP, kinds.TASK, kinds.NOTEBOOK)
    }
    records = usage_in(organization=organization, start=start)
    rows = records.values("project").annotate(**hours, tokens=Sum("amount", filter=Q(kind=kinds.TOKENS), default=0))
    stored: dict[str, int] = {}
    for project, amount in records.filter(kind=kinds.STORAGE).values_list("project", "amount"):
        stored[project] = max(stored.get(project, 0), amount)
    return [{**row, "stored": stored.get(row["project"], 0)} for row in rows.order_by("project")]
