"""How somebody hears about a role, and how a person without an account makes one with the link in the message."""

import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.selectors.scopes import account_exceeds, instance_admin
from datenstrecke.access.services.audit import audit_record
from datenstrecke.access.services.members import member_create
from datenstrecke.authentication.models import Invitation, Token
from datenstrecke.authentication.selectors import strangers_welcome
from datenstrecke.authentication.services.tokens import token_digest
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.mail import mail_allowed, mail_ready, mail_send
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User
from datenstrecke.users.services import user_lock, user_name_set, user_password_choose

logger = structlog.get_logger(__name__)

DAYS = 7
"""How long the link of an invitation works."""

WHERE = {"all": "", "prod": " in prod", "dev": " on branches"}


@dataclass(frozen=True)
class Welcome:
    """A role that somebody got, and how they hear about it."""

    binding: RoleBinding
    mail: str = "none"
    """`sent`, `failed`, or `none` when there is no mail server or nobody to write to."""
    link: str = ""
    """The invitation, for an administrator of the instance to pass on. Only when no mail has taken it along."""
    stuck: bool = False
    """Whether the person needs an invitation, which only an administrator of the instance can pass on."""

    @property
    def summary(self) -> str:
        """For the audit log."""
        who = f"{self.binding.email or self.binding.name} as {self.binding.role.name}"
        return f"{who}, link shown" if self.link else who


def member_add(
    *,
    project: Project | None,
    kind: str,
    principal: str,
    role: Role,
    environments: str,
    actor: User,
    token: Token | None = None,
    organization: Organization | None = None,
) -> Welcome:
    """Give a role to somebody and tell them. The mail follows the commit, so a failed one takes nothing back."""
    with transaction.atomic():
        binding = member_create(
            project=project,
            kind=kind,
            principal=principal,
            role=role,
            environments=environments,
            actor=actor,
            token=token,
            organization=organization,
        )
        if token and binding.pending and strangers_welcome():
            # The account would outlive the token, and could do more than it.
            raise ApplicationError(
                _("A token cannot invite anybody. Add this person in the Studio"), code="needs_session"
            )
    return member_tell(binding=binding, actor=actor)


def member_invite(*, binding: RoleBinding, actor: User, token: Token | None = None) -> Welcome:
    """Invite a member once more, with a new link."""
    if token:
        raise ApplicationError(_("A token cannot invite anybody"), code="needs_session")
    if not binding.pending:
        raise ApplicationError(_("This member has an account already"), code="has_account")
    welcome = member_tell(binding=binding, actor=actor)
    if welcome.mail == "sent" or welcome.link:
        return welcome
    if settings.DATENSTRECKE_PASSWORD_SIGN_IN:
        failed = _("The e-mail could not be sent. Ask an administrator of the instance to invite them")
        missing = _("No mail server is set up. Ask an administrator of the instance to invite them")
        raise ApplicationError(failed if mail_ready() else missing, code="needs_admin")
    failed = _("The e-mail could not be sent. Ask them to sign in with this address")
    missing = _("No mail server is set up. Ask them to sign in with this address")
    raise ApplicationError(failed if mail_ready() else missing, code="no_mail")


def member_tell(*, binding: RoleBinding, actor: User) -> Welcome:
    """Write to a person who got a role. If no mail goes out, an administrator gets the link of an invitation instead.

    Whoever sees the link can make the account and act as this person: with everything that others give them later, or
    as the second person that a review asks for. So nobody else gets to see it.
    """
    person = binding.user
    if person is None or person.kind != User.Kind.PERSON or person == actor or not person.is_active:
        return Welcome(binding)
    trusted = instance_admin(user=actor) and not account_exceeds(user=person, actor=actor)
    waits = person.pending and settings.DATENSTRECKE_PASSWORD_SIGN_IN
    invitation = None
    link = f"{settings.STUDIO_URL}/projects/{binding.project.slug}" if binding.project else settings.STUDIO_URL
    if waits and (mail_ready() or trusted):
        invitation, secret = invitation_create(binding=binding, actor=actor)
        # What is behind a # stays in the browser, so no log and no other site ever gets the secret.
        link = f"{settings.STUDIO_URL}/invitation#{secret}"
    mail = "none"
    if mail_ready():
        place = binding.project or binding.organization
        name = place.slug if place else "datenstrecke"
        where = f"{binding.place}{WHERE[binding.environments]}"
        sent = mail_allowed(to=person.email) and mail_send(
            to=person.email,
            subject=f"You have a role in {name}",
            text=f"{giver_name(actor)} gave you the role {binding.role.name} in {where}.",
            button="Choose a password to make your account" if invitation else "Open it here",
            link=link,
            note=f"The link works once, for {DAYS} days." if invitation else "",
        )
        mail = "sent" if sent else "failed"
    if invitation is None or mail == "sent" or not trusted:
        return Welcome(binding, mail, stuck=waits and mail != "sent")
    model_update(instance=invitation, fields=["shown"], data={"shown": True})
    return Welcome(binding, mail, link)


def giver_name(actor: User) -> str:
    """Who gave a role, for a mail to somebody who may not know them.

    People choose their names themselves, and could write anything into the mail that way, also the address of a page.
    So a name only counts if it consists of what names consist of. The address of an account is always right.
    """
    name = actor.label if re.fullmatch(r"(?:[\w '’-]|\.(?= |$)){1,60}", actor.label) else ""
    if not actor.email:
        return name or "A service account"
    return f"{name} ({actor.email})" if name else actor.email


@transaction.atomic
def invitation_create(*, binding: RoleBinding, actor: User) -> tuple[Invitation, str]:
    """An invitation to a role and its secret, which is stored as a hash. It takes the place of those from before,
    except for the ones of an administrator of the instance, which only another administrator replaces."""
    others = Invitation.objects.filter(binding=binding).select_related("created_by")
    makers = [] if instance_admin(user=actor) else [(item, item.created_by) for item in others]
    kept = [item for item, maker in makers if maker and instance_admin(user=maker)]
    others.exclude(id__in=[item.id for item in kept]).delete()
    secret = secrets.token_urlsafe(32)
    expires_at = timezone.now() + timedelta(days=DAYS)
    invitation = Invitation(binding=binding, digest=token_digest(secret), expires_at=expires_at, created_by=actor)
    invitation.full_clean()
    invitation.save()
    logger.info("person invited", user=str(binding.user_id), role=binding.role.name)
    return invitation, secret


def invitation_open(*, secret: str) -> Invitation:
    """The invitation behind a link that works. For all others there is one answer, so that nobody can guess."""
    known = Invitation.objects.select_related(
        "binding__user", "binding__role", "binding__project", "binding__organization", "created_by"
    )
    found = known.filter(digest=token_digest(secret), expires_at__gt=timezone.now()).first()
    if found and settings.DATENSTRECKE_PASSWORD_SIGN_IN and found.binding.pending:
        person, giver = found.binding.user, found.created_by
        # The account can have got more roles since then, and whoever saw the link can be no administrator any more.
        trusted = giver and instance_admin(user=giver) and not account_exceeds(user=person, actor=giver)
        if trusted or not found.shown:
            return found
    raise ApplicationError(_("This link does not work any more. Ask for a new invitation"), code="dead_link")


@transaction.atomic
def invitation_accept(*, secret: str, name: str, password: str) -> User:
    """Make the account that an invitation is for. It is pending no more, which ends every other link to it as well."""
    binding = invitation_open(secret=secret).binding
    # Two requests can come with the same link at once. The second one waits here, and then finds an account.
    user = user_lock(user=binding.user)
    if not user.pending:
        raise ApplicationError(_("This link does not work any more. Ask for a new invitation"), code="dead_link")
    user_name_set(user=user, name=name)
    user.save(update_fields=["first_name", "last_name"])
    user_password_choose(user=user, password=password)
    audit_record(actor=user, operation="invitation_accept", project=binding.project.slug if binding.project else "")
    return user
