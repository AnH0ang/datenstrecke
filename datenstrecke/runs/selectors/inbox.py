from dataclasses import dataclass
from datetime import datetime

from django.utils.translation import gettext

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import project_list_granted, project_list_readable, scope_granted
from datenstrecke.projects.models import PROD
from datenstrecke.runs.models import Approval, NodeExecution, Run
from datenstrecke.runs.selectors.approvals import approval_refusal
from datenstrecke.users.models import User


@dataclass(frozen=True)
class InboxItem:
    kind: str
    project: str
    environment: str
    run: Run
    node: str
    text: str
    created_at: datetime
    can_decide: bool
    refusal: str = ""
    """Why the project wants somebody else to decide."""

    @property
    def needs_other(self) -> bool:
        return bool(self.refusal)


def inbox_list(*, user: User) -> list[InboxItem]:
    """Approvals the user may give, and runs that failed in `prod` and have not succeeded since."""
    items = []
    projects = project_list_readable(user=user)
    waiting = Approval.objects.filter(run__project__in=projects, status=Approval.Status.WAITING)
    for approval in waiting.select_related("run__project", "run__created_by").defer("run__plan"):
        run = approval.run
        granted = scope_granted(
            user=user, scope=Scope.RUN_APPROVE, project=run.project.slug, environment=run.environment
        )
        refusal = approval_refusal(run=run, user=user)
        items.append(
            InboxItem(
                kind="approval",
                project=run.project.slug,
                environment=run.environment,
                run=run,
                node=approval.node,
                text=f"{approval.node} waits for an approval",
                created_at=approval.created_at,
                can_decide=granted and not refusal,
                refusal=gettext(refusal) if refusal else "",
            )
        )
    watched = projects & project_list_granted(user=user, scope=Scope.RUN_READ, environment=PROD)
    ended = Run.objects.filter(project__in=watched, environment=PROD, finished_at__isnull=False)
    last = ended.exclude(status=Run.Status.CANCELLED).order_by("project_id", "-finished_at").distinct("project_id")
    for newest in last.select_related("project").defer("plan"):
        if newest.status == Run.Status.FAILED:
            broken = newest.nodes.filter(status=NodeExecution.Status.FAILED).first()
            check = bool(broken and broken.error.startswith("checks failed"))
            items.append(
                InboxItem(
                    kind="check" if check else "run",
                    project=newest.project.slug,
                    environment=PROD,
                    run=newest,
                    node=broken.node if broken else "",
                    text=(f"{broken.node}: {broken.error}" if broken else newest.error) or "The run failed",
                    created_at=newest.finished_at or newest.created_at,
                    can_decide=False,
                )
            )
    return sorted(items, key=lambda item: item.created_at, reverse=True)
