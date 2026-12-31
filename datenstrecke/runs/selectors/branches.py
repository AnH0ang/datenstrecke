from dataclasses import dataclass
from datetime import datetime

from django.db.models import Max, Sum

from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project, environment_of
from datenstrecke.runs.models import NodeExecution, Snapshot


@dataclass(frozen=True)
class BranchState:
    """A branch, and what its environment holds."""

    name: str
    environment: str
    protected: bool
    commit: repositories.Commit
    ahead: int
    behind: int
    storage: int
    """Bytes of the snapshots that were built there first."""
    last_built_at: datetime | None


def branch_state_list(*, project: Project) -> list[BranchState]:
    sizes = Snapshot.objects.filter(project=project).values("environment").annotate(value=Sum("size"))
    storage = dict(sizes.values_list("environment", "value"))
    done = NodeExecution.objects.filter(run__project=project).exclude(status__in=NodeExecution.IDLE)
    built = dict(
        done.values("run__environment").annotate(value=Max("finished_at")).values_list("run__environment", "value")
    )
    states = []
    for branch in repositories.branch_list(project.folder):
        environment = environment_of(branch.name)
        states.append(
            BranchState(
                name=branch.name,
                environment=environment,
                protected=branch.name == MAIN,
                commit=branch.commit,
                ahead=branch.ahead,
                behind=branch.behind,
                storage=storage.get(environment, 0),
                last_built_at=built.get(environment),
            )
        )
    return states
