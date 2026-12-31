from dataclasses import dataclass

from django.db.models import Q, QuerySet

from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, BranchApproval, Project, ReviewRequest
from datenstrecke.projects.review import Review
from datenstrecke.projects.selectors.projects import manifest_get
from datenstrecke.users.models import User


@dataclass(frozen=True)
class GivenApproval:
    approval: BranchApproval
    counts: bool
    """False once the branch has a newer commit, or one that the reviewer stands behind."""


@dataclass(frozen=True)
class AskedReview:
    request: ReviewRequest
    current: bool
    """False once the branch has a commit that the answer did not know."""


@dataclass(frozen=True)
class BranchReview:
    """Whether a commit of a branch may be published, as far as other people have a say in it."""

    required: bool
    authors: list[str]
    """The addresses of everybody with a commit on the branch, also through a service token that they made."""
    nameless: bool
    """Whether a commit does not say which person stands behind it, so that anybody could be its author."""
    approvals: list[GivenApproval]
    """Newest first."""
    requests: list[AskedReview]
    """Whoever was asked first comes first."""

    @property
    def approved(self) -> bool:
        return any(given.counts for given in self.approvals)

    @property
    def missing(self) -> bool:
        return self.required and not self.approved


def review_rules_get(*, project: Project) -> Review:
    """The rules on `main`. One in a branch that wants to change them has no say in how that branch is published."""
    manifest = manifest_get(project=project, ref=MAIN)
    return (manifest and manifest.review) or Review()


def author_is(*, user: User, authors: list[str]) -> bool:
    return user.email.lower() in authors


def branch_review_get(*, project: Project, branch: str, commit: str) -> BranchReview:
    commits = repositories.commit_list_ahead(project.folder, commit)
    authors = sorted({address.lower() for item in commits for address in (item.email, item.committer)})
    nameless = any(item.committer == repositories.NOBODY for item in commits)
    approvals = BranchApproval.objects.filter(project=project, branch=branch).select_related("reviewer")
    return BranchReview(
        required=review_rules_get(project=project).publish,
        authors=authors,
        nameless=nameless,
        approvals=[
            GivenApproval(
                approval=item,
                counts=item.commit == commit and not nameless and not author_is(user=item.reviewer, authors=authors),
            )
            for item in approvals.order_by("-created_at")
        ],
        requests=[
            AskedReview(request=item, current=not item.answer or item.commit == commit)
            for item in review_request_list(project=project).filter(branch=branch)
        ],
    )


def review_request_list(*, project: Project) -> QuerySet[ReviewRequest]:
    return project.review_requests.select_related("reviewer", "asked_by").order_by("asked_at", "id")


def review_request_list_for(*, user: User, projects: QuerySet[Project]) -> list[tuple[ReviewRequest, str]]:
    """What a person should do about reviews: look at a branch, or change one of theirs. With the last commit of each
    branch. A branch that is gone, or that has nothing new for `main`, needs nobody."""
    waiting = Q(reviewer=user, answer=ReviewRequest.Answer.NONE)
    answered = Q(asked_by=user, answer=ReviewRequest.Answer.CHANGES)
    found = []
    known = ReviewRequest.objects.filter(waiting | answered, project__in=projects)
    for item in known.select_related("project", "reviewer", "asked_by"):
        folder = item.project.folder
        if not repositories.branch_exists(folder, item.branch):
            continue
        head = repositories.commit_get(folder, item.branch).id
        # Whoever has a newer commit on it has done something about the answer.
        done = item.answer and item.commit != head
        if not done and not repositories.contained(folder, head, MAIN):
            found.append((item, head))
    return found
