from contextlib import suppress
from itertools import count

import structlog
from django.db import IntegrityError, transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.catalog.selectors.offers import key_awaited
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.services.default_organization import organization_default_ensure
from datenstrecke.projects.models import PROD, Project
from datenstrecke.projects.services.projects import project_create
from datenstrecke.runs.services.runs import run_create
from datenstrecke.users.models import User
from datenstrecke.users.services import user_lock

logger = structlog.get_logger(__name__)

ATTEMPTS = 20
"""How many people can open their first demo at the same moment, such as in a course."""


@transaction.atomic
def demo_open(*, actor: User, organization: Organization | None = None) -> Project:
    """The demo project of a person. The first time, it is created and built, so that there is something to look at."""
    # Two clicks at once must not make two of them.
    person = user_lock(user=actor)
    if found := Project.objects.filter(created_by=person, demo=True).first():
        return found
    project = demo_create(actor=person, organization=organization or organization_default_ensure())
    run_create(project=project, environment=PROD, actor=person)
    logger.info("demo project created", project=project.slug, user=str(person.id))
    return project


def demo_create(*, actor: User, organization: Organization) -> Project:
    """Two people can choose the same key at once. The second one waits for the first, and then takes the next key."""
    for _attempt in range(ATTEMPTS):
        with suppress(IntegrityError):
            key = demo_key(organization=organization)
            return project_create(slug=key, actor=actor, template="churn", demo=True, organization=organization)
    raise ApplicationError(_("Many people are opening a demo right now. Try again in a moment"), code="busy")


def demo_key(*, organization: Organization) -> str:
    """`demo`, or the first of `demo-2`, `demo-3` and so on that nobody has or waits for."""
    taken = set(Project.objects.filter(slug__startswith="demo").values_list("slug", flat=True))
    names = (f"demo-{number}" if number > 1 else "demo" for number in count(1))
    return next(name for name in names if name not in taken and not key_awaited(name, organization=organization))
