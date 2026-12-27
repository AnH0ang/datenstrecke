from typing import Any

import django_filters
from django.db.models import Exists, OuterRef, Q, QuerySet

from datenstrecke.runs.models import NodeExecution, Run


class StatusFilter(django_filters.BaseInFilter, django_filters.CharFilter):
    """One status or more, separated by commas."""


class RunFilter(django_filters.FilterSet):
    status = StatusFilter(field_name="status", lookup_expr="in")
    starter = django_filters.CharFilter(method="starter_filter")
    """`person` or `trigger`."""
    node = django_filters.CharFilter(method="node_filter")
    """A transform by its name, a dataset by the step that writes it."""

    class Meta:
        model = Run
        fields = ("trigger",)

    def starter_filter(self, runs: QuerySet[Run], name: str, value: str) -> QuerySet[Any]:
        return runs.exclude(trigger="") if value == "trigger" else runs.filter(trigger="")

    def node_filter(self, runs: QuerySet[Run], name: str, value: str) -> QuerySet[Any]:
        steps = NodeExecution.objects.filter(Q(node=value) | Q(outputs__contains=[value]), run=OuterRef("id"))
        return runs.filter(Exists(steps))
