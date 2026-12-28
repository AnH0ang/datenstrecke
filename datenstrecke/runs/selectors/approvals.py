from datenstrecke.projects.selectors.reviews import review_rules_get
from datenstrecke.runs.models import Run
from datenstrecke.users.models import User


def approval_needs_other(*, run: Run, user: User) -> bool:
    """Whether the project wants somebody else to decide about a run: a person who did not start it."""
    if run.created_by_id != user.id and user.kind == User.Kind.PERSON:
        return False
    return review_rules_get(project=run.project).approval
