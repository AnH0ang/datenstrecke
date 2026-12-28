from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.assistant import schemas as s
from datenstrecke.server.domain.assistant.services.language_models import LanguageModelService
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class LanguageModelController(Controller):
    path = "/projects/{project:str}/language-models"
    tags = ["assistant"]
    dependencies = {"language_models": Provide(LanguageModelService, sync_to_thread=False)}

    @get(guards=[Requires(Scope.CONNECTION_READ)])
    async def language_model_list(
        self, current_project: m.Project, language_models: LanguageModelService
    ) -> s.LanguageModelList:
        """The language models that the assistant of a project can use."""
        found = await language_models.of_project(current_project)
        return s.LanguageModelList([s.LanguageModel.of(item) for item in found])

    @post("/{name:str}", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def language_model_set(
        self,
        name: str,
        data: s.LanguageModelInput,
        current_project: m.Project,
        language_models: LanguageModelService,
        db_session: Session,
    ) -> s.LanguageModel:
        """Connect a language model. A secret that is left out keeps its value, as long as the address is the same."""
        found = await language_models.define(current_project, name, data)
        await db_session.commit()
        return s.LanguageModel.of(found)

    @post("/{name:str}/delete", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def language_model_delete(
        self, name: str, current_project: m.Project, language_models: LanguageModelService, db_session: Session
    ) -> Deleted:
        """Disconnect a language model and forget its secrets. The conversations with it stay."""
        await language_models.remove(await language_models.get_one(project_id=current_project.id, name=name))
        await db_session.commit()
        return Deleted()

    @post("/{name:str}/test", guards=[Requires(Scope.CONNECTION_WRITE)])
    async def language_model_test(
        self, name: str, current_project: m.Project, language_models: LanguageModelService, db_session: Session
    ) -> s.LanguageModelTest:
        """Ask the model to use a tool, which is what the assistant needs it for."""
        found = await language_models.get_one(project_id=current_project.id, name=name)
        result = await language_models.test(found)
        await db_session.commit()
        return result
