import msgspec
from litestar import Controller, get

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.registry import schemas as s
from datenstrecke.server.domain.registry.queries import report_read, snapshot_find
from datenstrecke.server.domain.registry.services.questions import snapshot_ask
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


class EvaluationController(Controller):
    path = "/projects/{project:str}/evaluations/{node:str}/{fingerprint:str}"
    tags = ["registry"]

    @get(guards=[Requires(Scope.MODEL_READ)])
    async def evaluation_get(
        self, node: str, fingerprint: str, env: Environment, current_project: m.Project, db_session: Session
    ) -> s.EvaluationReport:
        """The curves, tables and explanations of one evaluation."""
        return await report_read(db_session, current_project, node, fingerprint)

    @post("/rows", guards=[Requires(Scope.DATASET_PREVIEW)])
    async def evaluation_row_list(
        self,
        node: str,
        fingerprint: str,
        data: s.EvaluationRowsInput,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
    ) -> s.EvaluationRows:
        """The rows behind a cell of the confusion matrix, or those that are predicted the worst."""
        snapshot = await snapshot_find(db_session, current_project, node, fingerprint, "evaluation")
        wanted = msgspec.to_builtins(data)
        found = await snapshot_ask(db_session, current_project, env, snapshot, "rows", **wanted)
        return msgspec.convert(found, s.EvaluationRows)
