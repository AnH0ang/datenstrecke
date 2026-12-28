from typing import Annotated

import msgspec
from litestar import Controller, get
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.registry import schemas as s
from datenstrecke.server.domain.registry.cards import card_text
from datenstrecke.server.domain.registry.queries import snapshot_find
from datenstrecke.server.domain.registry.services.questions import snapshot_ask
from datenstrecke.server.domain.registry.services.texts import note_set
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


class VersionController(Controller):
    path = "/projects/{project:str}/models/{node:str}/versions/{fingerprint:str}"
    tags = ["registry"]

    @get("/card", guards=[Requires(Scope.MODEL_READ)])
    async def model_card_export(
        self, node: str, fingerprint: str, env: Environment, current_project: m.Project, db_session: Session
    ) -> s.Markdown:
        """The card of one version as Markdown, with its metrics, its data and what people wrote."""
        return s.Markdown(await card_text(db_session, current_project, node, fingerprint))

    @post("/note", guards=[Requires(Scope.MODEL_WRITE)])
    async def model_note_set(
        self,
        node: str,
        fingerprint: str,
        data: s.ModelNoteInput,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> s.ModelNote:
        """Write a note about one version, and tag it."""
        snapshot = await snapshot_find(db_session, current_project, node, fingerprint, "model")
        note = await note_set(db_session, snapshot, text=data.text, tags=data.tags, actor=principal.user)
        await db_session.commit()
        return note

    @post("/score", guards=[Requires(Scope.MODEL_READ)], audited=False)
    async def model_score(
        self,
        node: str,
        fingerprint: str,
        data: s.ScoreInput,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
    ) -> s.Score:
        """What a version of a model says about a row that somebody typed, and why."""
        snapshot = await snapshot_find(db_session, current_project, node, fingerprint, "model")
        found = await snapshot_ask(
            db_session, current_project, env, snapshot, "score", row=data.row, threshold=data.threshold
        )
        return msgspec.convert(found, s.Score)

    @post("/counterfactuals", guards=[Requires(Scope.DATASET_PREVIEW)])
    async def model_counterfactual_list(
        self,
        node: str,
        fingerprint: str,
        data: s.CounterfactualInput,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
    ) -> s.CounterfactualList:
        """The smallest changes of a row after which a version says something else.

        The values come from rows of the training data, so this takes the scope for seeing rows.
        """
        if data.outcome is None and data.min is None and data.max is None:
            raise ApplicationError("Say what is wanted: an outcome, or min or max", code="no_wish")
        snapshot = await snapshot_find(db_session, current_project, node, fingerprint, "model")
        wish = msgspec.to_builtins(data)
        found = await snapshot_ask(db_session, current_project, env, snapshot, "counterfactual", **wish)
        return msgspec.convert(found, s.CounterfactualList)

    @get("/tree", guards=[Requires(Scope.MODEL_READ)])
    async def model_tree_get(
        self,
        node: str,
        fingerprint: str,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        number: Annotated[int, Parameter(ge=0, description="Counted from 0")] = 0,
        depth: Annotated[int, Parameter(ge=1, le=8)] = 4,
    ) -> s.TreeAnswer:
        """One of the trees of a version. A model that is not made of trees has none."""
        snapshot = await snapshot_find(db_session, current_project, node, fingerprint, "model")
        found = await snapshot_ask(db_session, current_project, env, snapshot, "tree", number=number, depth=depth)
        return msgspec.convert(found, s.TreeAnswer)
