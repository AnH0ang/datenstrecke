from dataclasses import dataclass

from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, BranchApproval, Project
from datenstrecke.projects.review import Review
from datenstrecke.projects.selectors.projects import manifest_get
from datenstrecke.users.models import User


@dataclass(frozen=True)
class GivenApproval:
    approval: BranchApproval
    counts: bool
    """False once the branch has a newer commit, or one of the reviewer."""


@dataclass(frozen=True)
class BranchReview:
    """Whether a commit of a branch may be published, as far as other people have a say in it."""

    required: bool
    authors: list[str]
    """The addresses of everybody with a commit on the branch."""
    approvals: list[GivenApproval]
    """Newest first."""

    @property
    def missing(self) -> bool:
        return self.required and not any(given.counts for given in self.approvals)


def review_rules_get(*, project: Project) -> Review:
    """The rules on `main`. One in a branch that wants to change them has no say in how that branch is published."""
    manifest = manifest_get(project=project, ref=MAIN)
    return (manifest and manifest.review) or Review()


def author_is(*, user: User, authors: list[str]) -> bool:
    return user.email.lower() in authors


def branch_review_get(*, project: Project, branch: str, commit: str) -> BranchReview:
    authors = sorted({item.email.lower() for item in repositories.commit_list_ahead(project.slug, commit)})
    approvals = BranchApproval.objects.filter(project=project, branch=branch).select_related("reviewer")
    return BranchReview(
        required=review_rules_get(project=project).publish,
        authors=authors,
        approvals=[
            GivenApproval(item, item.commit == commit and not author_is(user=item.reviewer, authors=authors))
            for item in approvals.order_by("-created_at")
        ],
    )
