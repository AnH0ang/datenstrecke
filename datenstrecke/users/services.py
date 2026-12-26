import structlog
from django.contrib.auth.models import Group
from django.db import transaction
from django.utils.text import slugify

from datenstrecke.projects.models import Project
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@transaction.atomic
def user_create(*, email: str, name: str = "", password: str | None = None) -> User:
    first, _, last = name.partition(" ")
    user = User(username=email.lower(), email=email.lower(), first_name=first, last_name=last)
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.full_clean()
    user.save()
    logger.info("user created", user=str(user.id))
    return user


@transaction.atomic
def group_sync(*, user: User, names: list[str]) -> None:
    """The groups of a person are those of the identity provider, at each sign-in."""
    before, after = set(user.groups.values_list("name", flat=True)), set(names)
    groups = [Group.objects.get_or_create(name=name)[0] for name in names]
    user.groups.set(groups)
    if before != after:
        logger.info("groups changed", user=str(user.id), added=sorted(after - before), removed=sorted(before - after))


@transaction.atomic
def service_account_create(*, project: Project, name: str) -> User:
    user = User(username=f"{project.slug}+{slugify(name)}", first_name=name, kind=User.Kind.SERVICE, project=project)
    user.set_unusable_password()
    user.full_clean()
    user.save()
    return user


@transaction.atomic
def service_account_delete(*, user: User) -> None:
    """Runs keep their starter, so the account is switched off and loses its tokens and bindings."""
    user.tokens.all().delete()
    user.bindings.all().delete()
    user.is_active = False
    user.save()
