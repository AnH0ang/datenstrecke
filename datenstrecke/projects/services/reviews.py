import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, BranchApproval, Project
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
    logger.info("branch approved", project=project.slug, branch=branch, commit=commit)
    return approval
