from django.db import transaction

from datenstrecke.assistant.models import Conversation


@transaction.atomic
def conversation_delete(*, conversation: Conversation) -> None:
    conversation.delete()
