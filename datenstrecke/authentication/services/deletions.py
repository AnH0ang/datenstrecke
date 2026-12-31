"""The end of an account."""

from typing import Any

import structlog
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.db import transaction
from django.db.models import F, Value
from django.db.models.functions import Replace
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import AuditEntry, RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import instance_admin
from datenstrecke.access.services import audit_record
from datenstrecke.assistant.models import Conversation
from datenstrecke.authentication.models import SecondFactor, Token
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services import notebook_session_stop
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.services.organizations import organization_delete
from datenstrecke.users.models import User
from datenstrecke.users.services import user_lock

logger = structlog.get_logger(__name__)


@transaction.atomic
def account_delete(*, user: User) -> None:
    """Forget a person. Everything that says who they are goes.

    The row stays without a name, because runs, reviews and approvals say that somebody has made them. The log of the
    installation gets the same name in the place of the address. Commits keep their author, because git cannot change
    one without changing every commit after it.
    """
    person = user_lock(user=user)
    organizations = organizations_left(user=person)
    email, name = person.email, f"deleted-{person.id.hex[-12:]}"
    for session in NotebookSession.objects.filter(owner=person, status__in=NotebookSession.ACTIVE):
        transaction.on_commit(lambda session=session: notebook_session_stop(session=session))
    for model in (Conversation, RoleBinding, SocialAccount, EmailAddress, SecondFactor, Token):
        model.objects.filter(user=person).delete()
    # Whoever left must not stand behind the token of a program any longer.
    Token.objects.filter(created_by=person).delete()
    for organization in organizations:
        organization_delete(organization=organization)
    person.groups.clear()
    values: dict[str, Any] = {
        "username": name, "email": "", "first_name": "Deleted", "last_name": "account", "is_active": False,
        "is_staff": False, "is_superuser": False, "usage_allowed": None, "usage_answered_at": None,
    }  # fmt: skip
    for field, value in values.items():
        setattr(person, field, value)
    person.set_unusable_password()
    person.save()
    if email:
        # An address can be a part of a longer one, but only behind a letter, a digit or one of these signs.
        AuditEntry.objects.filter(principal=email).update(principal=name)
        AuditEntry.objects.filter(target__iregex=rf"(^|[^\w.+-]){sql_escape(email)}($|[^\w.-])").update(
            target=Replace(F("target"), Value(email), Value(name))
        )
    audit_record(actor=person, operation="account_delete")
    logger.info("account deleted", user=str(person.id))


def sql_escape(text: str) -> str:
    """An address as a part of a regular expression of Postgres."""
    return "".join(f"\\{letter}" if not letter.isalnum() else letter for letter in text)


def organizations_left(*, user: User) -> list[Organization]:
    """The organisations that nobody would be in any more. They go with the account.

    One with projects or other people needs somebody who can still give roles, and so does the instance.
    """
    if instance_admin(user=user) and not others_hold(user=user, scope=Scope.INSTANCE_ADMIN, organization=None):
        raise ApplicationError(
            _("You are the last administrator of the installation. Give somebody else the role first"),
            code="last_admin",
        )
    empty = []
    for organization in Organization.objects.filter(bindings__user=user).distinct():
        if others_hold(user=user, scope=Scope.ORGANIZATION_UPDATE, organization=organization):
            continue
        others = RoleBinding.objects.filter(organization=organization).exclude(user=user)
        if organization.projects.exists() or others.exists():
            raise ApplicationError(
                _("You are the last administrator of {name}. Give somebody else the role or delete its projects first"),
                code="last_admin",
                values={"name": organization.name},
            )
        if Organization.objects.exclude(id=organization.id).exists():
            empty.append(organization)
    return empty


def others_hold(*, user: User, scope: Scope, organization: Organization | None) -> bool:
    """Whether somebody else holds a scope in an organisation, or on the instance."""
    others = RoleBinding.objects.filter(project=None, organization=organization).exclude(user=user)
    active = others.exclude(user__is_active=False).select_related("role")
    return any(scope in item.role.scopes or "*" in item.role.scopes for item in active)
