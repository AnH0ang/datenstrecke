from typing import Any

from django.db.models import Q, QuerySet

from datenstrecke.access.filters import AuditEntryFilter
from datenstrecke.access.models import AuditEntry
from datenstrecke.common.utils import get_object
from datenstrecke.projects.models import Project


def audit_list(*, project: str | None = None, filters: dict[str, Any] | None = None) -> QuerySet[AuditEntry]:
    """The log of the instance, or of one project. Whoever has its name now does not see what an earlier one did."""
    entries = AuditEntry.objects.all()
    if project is not None:
        found = get_object(Project, slug=project)
        # Entries from before had only the name.
        entries = entries.filter(
            Q(project_key=found.id.hex) | Q(project=project, project_key="", created_at__gte=found.created_at)
        )
    return AuditEntryFilter(filters or {}, entries).qs
