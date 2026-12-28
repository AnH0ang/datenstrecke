from uuid import UUID

from litestar import Controller, get
from litestar.di import Provide
from litestar.response import Stream

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.assistant import schemas as s
from datenstrecke.server.domain.assistant.services.answers import answer_stream
from datenstrecke.server.domain.assistant.services.conversations import ConversationService
from datenstrecke.server.domain.assistant.services.language_models import LanguageModelService
from datenstrecke.server.lib.openapi import file_answer
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted

EVENTS = "text/event-stream"


class ConversationController(Controller):
    path = "/projects/{project:str}/conversations"
    tags = ["assistant"]
    guards = [Requires(Scope.ASSISTANT_USE)]
    dependencies = {"conversations": Provide(ConversationService, sync_to_thread=False)}

    @get("/latest")
    async def conversation_latest(
        self, current_project: m.Project, conversations: ConversationService, principal: Principal
    ) -> s.Conversation:
        """What the caller and the assistant said last, to go on with it."""
        return await conversations.latest(current_project, principal.user)

    @post("/{conversation:uuid}/delete")
    async def conversation_delete(
        self,
        conversation: UUID,
        current_project: m.Project,
        conversations: ConversationService,
        principal: Principal,
        db_session: Session,
    ) -> Deleted:
        """Delete a conversation of the caller with all of its messages."""
        await conversations.remove(current_project, principal.user, conversation)
        await db_session.commit()
        return Deleted()

    @post("/{conversation:uuid}/answers", answer=file_answer(EVENTS, binary=False))
    async def answer_create(
        self,
        conversation: UUID,
        data: s.Question,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> Stream:
        """One step of an answer, as a stream for the AI SDK. The first message creates the conversation."""
        models = LanguageModelService(db_session)
        language_model = await models.get_one(project_id=current_project.id, name=data.language_model)
        pieces = answer_stream(
            project=current_project,
            user=principal.user,
            language_model=language_model,
            conversation=conversation,
            question=data,
        )
        # Caddy compresses text, and would hold pieces back to do so.
        headers = {"x-vercel-ai-ui-message-stream": "v1", "Cache-Control": "no-cache, no-transform"}
        return Stream(pieces, media_type=EVENTS, headers=headers)
