from dataclasses import dataclass

from django.db.models import Case, CharField, Count, DurationField, ExpressionWrapper, F, Sum, Value, When

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects.models import PROD
from datenstrecke.runs.models import Run
from datenstrecke.runs.selectors.pools import pool_list


@dataclass(frozen=True)
class RunCount:
    project: str
    environment: str
    """`prod`, or `dev` for every branch. Branches come and go, and each would be a series of its own."""
    status: str
    runs: int
    finished: int
    """Those that have started and ended. One that was cancelled before it began has no duration."""
    seconds: float


def run_count_list() -> list[RunCount]:
    kind = Case(When(environment=PROD, then=Value("prod")), default=Value("dev"), output_field=CharField())
    took = ExpressionWrapper(F("finished_at") - F("started_at"), output_field=DurationField())
    rows = (
        Run.objects.order_by()
        .annotate(kind=kind, took=took)
        .values("project__slug", "kind", "status")
        .annotate(runs=Count("id"), finished=Count("took"), total=Sum("took"))
        .values_list("project__slug", "kind", "status", "runs", "finished", "total")
    )
    return [
        RunCount(project, kind, status, runs, finished, total.total_seconds() if total else 0)
        for project, kind, status, runs, finished, total in rows
    ]


@dataclass(frozen=True)
class PoolCount:
    pool: str
    workers: int
    running: int
    waiting: int


def pool_count_list() -> list[PoolCount] | None:
    """What every pool has to do, and who does it. None when Temporal cannot be asked."""
    try:
        return [
            PoolCount(pool["name"], len(pool["workers"]), pool["running"], temporal.pool_waiting(pool["name"]))
            for pool in pool_list()
        ]
    except (ApplicationError, TimeoutError):
        return None
