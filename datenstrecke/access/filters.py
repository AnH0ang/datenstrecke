from typing import Any

import django_filters
from django.db.models import Q, QuerySet

from datenstrecke.access.models import AuditEntry


class AuditEntryFilter(django_filters.FilterSet):
    search = django_filters.CharFilter(method="search_filter")
    """Part of a principal, an operation or a target."""

    class Meta:
        model = AuditEntry
        fields: tuple[str, ...] = ()

    def search_filter(self, entries: QuerySet[AuditEntry], name: str, value: str) -> QuerySet[Any]:
        return entries.filter(
            Q(principal__icontains=value) | Q(operation__icontains=value) | Q(target__icontains=value)
        )
