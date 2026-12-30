from django.utils.translation import gettext_noop as _

from datenstrecke.projects.selectors.reviews import review_rules_get
from datenstrecke.runs.models import Run
from datenstrecke.users.models import User


def approval_refusal(*, run: Run, user: User) -> str:
    """Why the project wants somebody else to decide about a run. Empty when the user may."""
    if run.created_by_id == user.id or user.kind != User.Kind.PERSON:
        reason = _("A person who did not start the run has to decide")
    elif run.token_maker_id == user.id:
        reason = _("You made the token that started the run, so somebody else has to decide")
    elif run.created_by.kind == User.Kind.SERVICE and not run.trigger and run.token_maker_id is None:
        reason = _("Nobody can decide, because the token that started the run does not say who made it")
    else:
        # What a trigger started belongs to nobody.
        return ""
    return reason if review_rules_get(project=run.project).approval else ""
