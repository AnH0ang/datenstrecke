from dataclasses import dataclass
from datetime import datetime

from django.db.models import QuerySet
from django.utils.translation import gettext

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import project_list_granted, project_list_readable
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.projects.models import PROD, Project, ReviewRequest
from datenstrecke.projects.selectors.reviews import review_request_list_for
from datenstrecke.runs.models import Alert, Approval, NodeExecution, Run
from datenstrecke.runs.selectors.alerts import FAILURES, build_subject
from datenstrecke.runs.selectors.approvals import approval_refusal
from datenstrecke.users.models import User


@dataclass(frozen=True)
class InboxItem:
    kind: str
    project: str
    environment: str
    created_at: datetime
    text: str = ""
    run: Run | None = None
    node: str = ""
    can_decide: bool = False
    refusal: str = ""
    """Why the project wants somebody else to decide."""
    person: str = ""
    """Who asked for a review, or for changes."""
    assignee: str = ""
    """Who looks after a failure."""
    mine: bool = False
    """Whether it was given to the reader by name."""

    @property
    def needs_other(self) -> bool:
        return bool(self.refusal)


def inbox_list(*, user: User) -> list[InboxItem]:
    """Approvals the user may give, reviews they were asked for, and what is broken in `prod`."""
    projects = project_list_readable(user=user)
    items = [
        *approval_items(user=user, projects=projects),
        *review_items(user=user, projects=projects),
        *failure_items(user=user, projects=projects),
    ]
    return sorted(items, key=lambda item: item.created_at, reverse=True)


def approval_items(*, user: User, projects: QuerySet[Project]) -> list[InboxItem]:
    items = []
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
    return items


def review_items(*, user: User, projects: QuerySet[Project]) -> list[InboxItem]:
    """Branches that the user should look at, and their own ones that somebody wants changed."""
    items = []
    for request in review_request_list_for(user=user, projects=projects):
        changes = request.answer == ReviewRequest.Answer.CHANGES
        items.append(
            InboxItem(
                kind="changes" if changes else "review",
                project=request.project.slug,
                environment=request.branch,
                text=request.comment if changes else request.message,
                created_at=(request.answered_at if changes else None) or request.asked_at,
                person=request.reviewer.label if changes else request.asked_by.label,
                mine=True,
            )
        )
    return items


def failure_items(*, user: User, projects: QuerySet[Project]) -> list[InboxItem]:
    """Projects whose last run in `prod` has failed, unless somebody has said that this is done with, and every build
    that the user looks after until it works."""
    watched = projects & project_list_granted(user=user, scope=Scope.RUN_READ, environment=PROD)
    ended = Run.objects.filter(project__in=watched, environment=PROD, finished_at__isnull=False)
    last = ended.exclude(status=Run.Status.CANCELLED).order_by("project_id", "-finished_at").distinct("project_id")
    failed = [run for run in last.select_related("project").defer("plan") if run.status == Run.Status.FAILED]
    alerts = Alert.objects.filter(project__in=watched, event__in=FAILURES).select_related("assignee", "run__project")
    known = {(item.project_id, item.subject): item for item in alerts.order_by("updated_at")}
    own = [item.run for item in known.values() if item.assignee_id == user.id and item.run]
    items = []
    for run in {run.id: run for run in [*failed, *own]}.values():
        alert = known.get((run.project_id, build_subject(run)))
        if alert is None:
            continue
        broken = run.nodes.filter(status=NodeExecution.Status.FAILED).first()
        check = bool(broken and broken.error.startswith("checks failed"))
        items.append(
            InboxItem(
                kind="check" if check else "run",
                project=run.project.slug,
                environment=PROD,
                run=run,
                node=broken.node if broken else "",
                text=(f"{broken.node}: {broken.error}" if broken else run.error) or "The run failed",
                created_at=run.finished_at or run.created_at,
                assignee=alert.assignee.label if alert.assignee else "",
                mine=alert.assignee_id == user.id,
            )
        )
    return items
