from uuid import UUID

from django.utils.crypto import constant_time_compare
from django.utils.translation import gettext_noop as _

from datenstrecke.authentication.services.tokens import token_digest
from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.runs.models import TriggerWebhook


def trigger_webhook_get(*, webhook: UUID, secret: str) -> TriggerWebhook:
    """The webhook of an address. One answer for everything that is wrong with it, so that nobody can guess."""
    found = TriggerWebhook.objects.select_related("project").filter(id=webhook).first()
    if found is None or not constant_time_compare(found.digest, token_digest(secret)):
        raise NotFoundError(_("This address is unknown, or it was taken back"))
    return found
