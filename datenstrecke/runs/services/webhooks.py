"""Addresses that start a trigger from outside, without a token of a person."""

import secrets
from typing import Any

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.services.audit import audit_record
from datenstrecke.authentication.services.tokens import token_digest
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import Run, TriggerWebhook
from datenstrecke.runs.selectors.triggers import trigger_get
from datenstrecke.runs.services.triggers import trigger_account_get, trigger_start
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@transaction.atomic
def trigger_webhook_create(*, project: Project, name: str, actor: User) -> tuple[TriggerWebhook, str]:
    """The address of a trigger and its secret, which is shown once. An address that it had before stops to work."""
    if not trigger_get(project=project, name=name).webhook:
        raise ApplicationError(
            _("The trigger {name} has no `webhook: true` on main"), code="no_webhook", values={"name": name}
        )
    TriggerWebhook.objects.filter(project=project, name=name).delete()
    secret = secrets.token_urlsafe(32)
    webhook = TriggerWebhook(project=project, name=name, digest=token_digest(secret), created_by=actor)
    webhook.full_clean()
    webhook.save()
    return webhook, secret


@transaction.atomic
def trigger_webhook_delete(*, webhook: TriggerWebhook) -> None:
    webhook.delete()


def trigger_webhook_call(*, webhook: TriggerWebhook, params: dict[str, Any]) -> Run:
    """Start the trigger of an address. The audit log names the trigger account, because nobody is signed in."""
    project, outcome = webhook.project, AuditEntry.Outcome.FAILED
    model_update(instance=webhook, fields=["used_at"], data={"used_at": timezone.now()})
    try:
        run = trigger_start(project=project, name=webhook.name, params=params)
        outcome = AuditEntry.Outcome.ALLOWED
    finally:
        audit_record(
            actor=trigger_account_get(project=project),
            operation="trigger_webhook_call",
            project=project.slug,
            environment=PROD,
            target=webhook.name,
            outcome=outcome,
        )
    logger.info("trigger called", run=str(run.id), project=project.slug, trigger=webhook.name)
    return run
