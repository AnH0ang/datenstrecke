from typing import Annotated

from litestar import Controller, get
from litestar.concurrency import sync_to_thread
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects.schemas import FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create, path_check
from datenstrecke.server.domain.registry import schemas as s
from datenstrecke.server.domain.registry.queries import card_find, snapshot_find, versions_read
from datenstrecke.server.domain.registry.services.pointers import version_promote
from datenstrecke.server.domain.registry.services.texts import card_set
from datenstrecke.server.domain.registry.training import notebook_text, training_read
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post

Fingerprint = Annotated[str, Parameter(description="Of the snapshot of the version")]


class ModelController(Controller):
    path = "/projects/{project:str}/models/{node:str}"
    tags = ["registry"]

    @get(guards=[Requires(Scope.MODEL_READ)])
    async def model_get(self, node: str, env: Environment, current_project: m.Project, db_session: Session) -> s.Model:
        """Versions of a model with their metrics, evaluations and the environments that use them."""
        card = await card_find(db_session, current_project, node)
        return s.Model(node, card, await versions_read(db_session, current_project, node))

    @get("/training", guards=[Requires(Scope.MODEL_READ)])
    async def model_training_get(
        self,
        node: str,
        env: Environment,
        fingerprint: Fingerprint,
        current_project: m.Project,
        db_session: Session,
    ) -> s.Training:
        """What a version was chosen from, what the search tried, and how it did on each part of the rows."""
        return training_read(await snapshot_find(db_session, current_project, node, fingerprint, "model"))

    @get("/code", guards=[Requires(Scope.MODEL_READ)])
    async def model_code_get(
        self,
        node: str,
        env: Environment,
        fingerprint: Fingerprint,
        current_project: m.Project,
        db_session: Session,
    ) -> s.NotebookText:
        """The training code of a version, as the text of a marimo notebook."""
        snapshot = await snapshot_find(db_session, current_project, node, fingerprint, "model")
        return s.NotebookText(await sync_to_thread(notebook_text, snapshot))

    @post("/notebook", guards=[Requires(Scope.CODE_WRITE)])
    async def model_notebook_create(
        self,
        node: str,
        data: s.TrainingNotebookInput,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> s.NotebookPath:
        """Commit the training code of a version to a branch, as a notebook."""
        snapshot = await snapshot_find(db_session, current_project, node, data.fingerprint, "model")
        path = path_check(f"notebooks/{data.name}.py")
        await commit_create(
            current_project,
            branch=data.branch,
            message=f"Add the training code of {node}",
            files=[FileWrite(path, await sync_to_thread(notebook_text, snapshot))],
            actor=principal.user,
        )
        return s.NotebookPath(path)

    @post("/pointer", guards=[Requires(Scope.MODEL_PROMOTE)])
    async def model_pointer_move(
        self,
        node: str,
        data: s.PointerInput,
        env: Environment,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> s.PointerMoved:
        """Make a version the current one in an environment, forward or back."""
        snapshot = await snapshot_find(db_session, current_project, node, data.fingerprint, "model")
        await version_promote(db_session, current_project, env, snapshot, actor=principal.user)
        await db_session.commit()
        return s.PointerMoved(env, snapshot.fingerprint)

    @post("/card", guards=[Requires(Scope.MODEL_WRITE)])
    async def model_card_set(
        self,
        node: str,
        data: s.ModelCardInput,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> s.ModelCard:
        """Say what a model is for and where it must not be used."""
        card = await card_set(db_session, current_project, node, data, actor=principal.user)
        await db_session.commit()
        return card
