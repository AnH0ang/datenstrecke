from uuid import UUID

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.selectors import colleague_list
from datenstrecke.authentication.services.invitations import giver_name
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.mail import person_tell
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, BranchApproval, Project, ReviewRequest
from datenstrecke.projects.selectors.projects import changes_link
from datenstrecke.projects.selectors.reviews import author_is, branch_review_get
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def branch_approve(*, project: Project, branch: str, commit: str, comment: str, actor: User) -> BranchApproval:
    """Say that a branch may be published as it is at a commit, which is the one that the reviewer has looked at."""
    if branch == MAIN or not repositories.branch_exists(project.folder, branch):
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    if commit != repositories.commit_get(project.folder, branch).id:
        raise ApplicationError(
            _("{branch} has a newer commit. Look at it first"), code="stale_branch", values={"branch": branch}
        )
    review = branch_review_get(project=project, branch=branch, commit=commit)
    if not review.authors:
        raise ApplicationError(_("The branch changes nothing"), code="nothing_to_do")
    if actor.kind != User.Kind.PERSON:
        raise ApplicationError(_("Only a person can approve a branch"), code="not_a_person")
    if review.nameless:
        message = _("Nobody can approve {branch}, because a commit on it does not say which person stands behind it")
        raise ApplicationError(message, code="nameless_commit", values={"branch": branch})
    if author_is(user=actor, authors=review.authors):
        message = _(
            "You have a commit on {branch}, or made the token that wrote one, so somebody else has to approve it"
        )
        raise ApplicationError(message, code="own_branch", values={"branch": branch})
    values = {"project": project, "branch": branch, "commit": commit, "reviewer": actor}
    approval = BranchApproval.objects.filter(**values).first() or BranchApproval(**values)
    approval.comment = comment
    approval.full_clean()
    approval.save()
    asked = project.review_requests.filter(branch=branch, reviewer=actor).first()
    if asked:
        request_answer(request=asked, answer=ReviewRequest.Answer.APPROVED, commit=commit, comment=comment)
    logger.info("branch approved", project=project.slug, branch=branch, commit=commit)
    return approval


@transaction.atomic
def review_ask(*, project: Project, branch: str, reviewers: list[UUID], message: str, actor: User) -> None:
    """Ask people to look at a branch. Whoever was asked before is asked once more, about how it is now."""
    if branch == MAIN or not repositories.branch_exists(project.folder, branch):
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    commit = repositories.commit_get(project.folder, branch).id
    review = branch_review_get(project=project, branch=branch, commit=commit)
    if not review.authors:
        raise ApplicationError(_("The branch changes nothing"), code="nothing_to_do")
    people = {item.user.id: item for item in colleague_list(project=project, user=actor)}
    for reviewer in reviewers:
        person = people.get(reviewer)
        if person is None or not person.can_publish:
            raise ApplicationError(_("A reviewer has to be somebody who may publish this project"), code="no_reviewer")
        if author_is(user=person.user, authors=review.authors):
            message_own = _("{name} has a commit on {branch}, so somebody else has to look at it")
            raise ApplicationError(message_own, code="own_branch", values={"name": person.user.label, "branch": branch})
        values = {
            "asked_by": actor,
            "asked_at": timezone.now(),
            "message": message,
            "answer": ReviewRequest.Answer.NONE,
            "comment": "",
            "commit": "",
            "answered_at": None,
        }
        ReviewRequest.objects.update_or_create(project=project, branch=branch, reviewer=person.user, defaults=values)
        if person.user != actor:
            person_tell(
                person=person.user,
                subject=f"A review is waiting for you in {project.slug}",
                text=f"{giver_name(actor)} asks you to review {branch_name(branch)} of the project {project.slug}.",
                button="Look at the changes",
                link=changes_link(project=project, branch=branch),
            )
        logger.info("review asked for", project=project.slug, branch=branch, reviewer=str(person.user.id))


@transaction.atomic
def review_withdraw(*, project: Project, branch: str, reviewer: UUID) -> None:
    """Somebody need not look at a branch any more. What they have approved stays."""
    project.review_requests.filter(branch=branch, reviewer_id=reviewer).delete()


@transaction.atomic
def review_refuse(*, project: Project, branch: str, commit: str, comment: str, actor: User) -> ReviewRequest:
    """Ask for changes. It takes an approval back that the same person gave before."""
    if branch == MAIN or not repositories.branch_exists(project.folder, branch):
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    if commit != repositories.commit_get(project.folder, branch).id:
        raise ApplicationError(
            _("{branch} has a newer commit. Look at it first"), code="stale_branch", values={"branch": branch}
        )
    request = project.review_requests.select_related("asked_by").filter(branch=branch, reviewer=actor).first()
    if request is None:
        raise ApplicationError(_("Nobody has asked you to review {branch}"), values={"branch": branch})
    if not comment.strip():
        raise ApplicationError(_("Say what has to change"), code="no_comment")
    BranchApproval.objects.filter(project=project, branch=branch, reviewer=actor).delete()
    request_answer(request=request, answer=ReviewRequest.Answer.CHANGES, commit=commit, comment=comment)
    logger.info("changes asked for", project=project.slug, branch=branch, commit=commit)
    return request


def request_answer(*, request: ReviewRequest, answer: str, commit: str, comment: str) -> None:
    """Keep the answer to a request, and tell whoever has asked."""
    data = {"answer": answer, "commit": commit, "comment": comment, "answered_at": timezone.now()}
    model_update(instance=request, fields=[*data], data=data)
    if request.asked_by == request.reviewer:
        return
    slug, approved = request.project.slug, answer == ReviewRequest.Answer.APPROVED
    did = "approved" if approved else "asks for changes to"
    person_tell(
        person=request.asked_by,
        subject=f"Your branch in {slug} is approved" if approved else f"Your branch in {slug} needs changes",
        text=f"{giver_name(request.reviewer)} {did} {branch_name(request.branch)} of the project {slug}.",
        button="Open the branch",
        link=changes_link(project=request.project, branch=request.branch),
    )


def branch_name(branch: str) -> str:
    """A branch in a mail. A name with a dot could be read as the address of a page."""
    return "a branch" if "." in branch else f"the branch {branch}"
