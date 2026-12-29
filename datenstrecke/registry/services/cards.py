from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.registry.models import ModelCard
from datenstrecke.runs.models import Snapshot
from datenstrecke.users.models import User


def model_card_set(
    *, project: Project, node: str, purpose: str, limitations: str, contact: str, actor: User
) -> ModelCard:
    """What only a person can say about a model."""
    if not Snapshot.objects.filter(project=project, node=node, kind=Snapshot.Kind.MODEL).exists():
        raise ApplicationError(_("{node} is not a model that was trained"), code="not_a_model", values={"node": node})
    values = {
        "purpose": purpose.strip(),
        "limitations": limitations.strip(),
        "contact": contact.strip(),
        "edited_by": actor,
    }
    ModelCard(project=project, node=node, **values).full_clean(validate_unique=False, validate_constraints=False)
    return ModelCard.objects.update_or_create(project=project, node=node, defaults=values)[0]
