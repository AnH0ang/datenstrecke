import structlog
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@transaction.atomic
def user_create(*, email: str, name: str = "", password: str | None = None) -> User:
    address = email_normalize(email)
    user = User(username=address, email=address)
    user_name_set(user=user, name=name)
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.full_clean()
    user.save()
    logger.info("user created", user=str(user.id))
    return user


def user_name_set(*, user: User, name: str) -> None:
    """Take a name apart, for whoever saves the account. It is one line, wherever it is shown later."""
    user.first_name, _, user.last_name = " ".join(name.split()).partition(" ")


def user_lock(*, user: User) -> User:
    """The account as it is now, for a change that depends on its password. Whoever comes second waits for the first,
    and then sees what that one has done. Only inside of a transaction."""
    return User.objects.select_for_update().get(id=user.id)


def user_password_set(*, user: User, password: str) -> User:
    """It saves the password alone, because everything else that `user` holds can be old."""
    return model_update(instance=user, fields=["password"], data={"password": make_password(password)})[0]


def user_password_choose(*, user: User, password: str) -> User:
    """Set the password that a person asks for. It has to be a good one, and ends every session."""
    validate_password(password, user=user)
    data = {"password": make_password(password), "password_changed_at": timezone.now()}
    return model_update(instance=user, fields=[*data], data=data)[0]


def user_password_unset(*, user: User) -> User:
    """No password opens the account any more. This also ends every session, as a new password does."""
    user.set_unusable_password()
    user.save(update_fields=["password"])
    return user


def user_usage_answer(*, user: User, allowed: bool) -> User:
    """Keep whether the person agrees to usage data. A second answer replaces the first, in both directions."""
    data = {"usage_allowed": allowed, "usage_answered_at": timezone.now()}
    return model_update(instance=user, fields=[*data], data=data)[0]


def group_ensure(*, name: str) -> Group:
    """The group with a name. It is made when there is none, also before anybody of it has signed in."""
    Group(name=name).full_clean(validate_unique=False)
    # Two people of a new group can sign in at once, which only `get_or_create` survives.
    return Group.objects.get_or_create(name=name)[0]


@transaction.atomic
def group_sync(*, user: User, names: list[str]) -> None:
    """The groups of a person are those of the identity provider, at each sign-in."""
    before, after = set(user.groups.values_list("name", flat=True)), set(names)
    groups = [group_ensure(name=name) for name in names]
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
    if user.built_in:
        raise ApplicationError(_("Triggers need this account"), code="built_in_account")
    user.tokens.all().delete()
    user.bindings.all().delete()
    model_update(instance=user, fields=["is_active"], data={"is_active": False})
