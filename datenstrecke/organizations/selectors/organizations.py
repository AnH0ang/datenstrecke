from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from django.db.models import Count, Q, QuerySet, Sum
from django.utils import timezone

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import organization_list_granted
from datenstrecke.authentication.models import Token
from datenstrecke.organizations.models import Organization, UsageRecord
from datenstrecke.runs.models import Snapshot
from datenstrecke.users.models import User

type Kinds = dict[str, float]


@dataclass(frozen=True)
class KnownOrganization:
    """An organisation that somebody may know of."""

    organization: Organization
    projects: int
    creates_projects: bool
    """Whether they can create projects in it."""


def organization_list_known(*, user: User, token: Token | None) -> list[KnownOrganization]:
    """The organisations that somebody may read, and those in which they can create projects."""
    readable = organization_list_granted(user=user, scope=Scope.ORGANIZATION_READ, token=token)
    open_to = organization_list_granted(user=user, scope=Scope.PROJECT_CREATE, token=token)
    creatable = {*open_to.values_list("id", flat=True)}
    known = Organization.objects.filter(id__in={*readable.values_list("id", flat=True)} | creatable)
    counts = dict(known.annotate(count=Count("projects")).values_list("id", "count"))
    return [
        KnownOrganization(
            organization=organization,
            projects=counts[organization.id],
            creates_projects=organization.id in creatable,
        )
        for organization in known.order_by("name")
    ]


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
