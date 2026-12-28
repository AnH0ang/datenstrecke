"""Questions about the rows of an environment that belong to no flow. The engine answers them, as it does previews."""

from typing import Annotated, Any

import msgspec
from litestar import Controller, Request, Response, get
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.audit import audit_target
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.explorations import schemas as s
from datenstrecke.server.domain.flows.tasks import rows_run, task_run
from datenstrecke.server.lib.arrow import ARROW, rows_answer
from datenstrecke.server.lib.openapi import file_answer
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


def exploration(type: str, **values: Any) -> dict[str, Any]:
    """`type` names a class in `engine/explorations`, and `values` are its fields."""
    return {"type": type, **values}


class ExplorationController(Controller):
    path = "/projects/{project:str}"
    tags = ["explorations"]

    @post(
        "/nodes/{node:str}/rows",
        guards=[Requires(Scope.DATASET_PREVIEW)],
        answer=file_answer(ARROW),
    )
    async def row_list(
        self, node: str, data: s.RowsInput, env: Environment, current_project: m.Project, db_session: Session
    ) -> Response[bytes]:
        """One page of the rows of a dataset, filtered and sorted over all of them, as an Arrow stream.

        The header `X-Preview` holds the number of rows that fit the filters.
        """
        wanted = exploration("rows", node=node, **msgspec.to_builtins(data))
        return rows_answer(*await rows_run(db_session, current_project, env, "explore", exploration=wanted))

    @post("/query", guards=[Requires(Scope.DATASET_PREVIEW)], answer=file_answer(ARROW))
    async def query_run(
        self,
        request: Request,
        data: s.QueryInput,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
    ) -> Response[bytes]:
        """The first rows of a Polars SQL query over the datasets of a project, as an Arrow stream.

        The header `X-Preview` holds the number of all its rows. A query reads datasets only, and changes nothing.
        """
        wanted = exploration("rows", **msgspec.to_builtins(data))
        answer, rows = await rows_run(db_session, current_project, env, "explore", exploration=wanted)
        audit_target(request, *answer["datasets"])
        return rows_answer(answer, rows)

    @post("/charts", guards=[Requires(Scope.DATASET_PREVIEW)])
    async def chart_create(
        self,
        request: Request,
        data: s.ChartInput,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
    ) -> s.Chart:
        """The numbers behind a chart of a dataset, or of a query over the datasets."""
        wanted = exploration("chart", **msgspec.to_builtins(data))
        chart = await task_run(db_session, current_project, env, "explore", exploration=wanted)
        audit_target(request, *chart["datasets"])
        return msgspec.convert(chart, s.Chart)

    @get("/nodes/{node:str}/profile", guards=[Requires(Scope.DATASET_READ)])
    async def profile_get(
        self, node: str, env: Environment, current_project: m.Project, db_session: Session
    ) -> s.DatasetProfile:
        """Statistics of a dataset, computed now: for one without a snapshot, or with a snapshot from before them."""
        wanted = exploration("profile", node=node)
        found = await task_run(db_session, current_project, env, "explore", exploration=wanted)
        return msgspec.convert(found, s.DatasetProfile)

    @get("/nodes/{node:str}/relations", guards=[Requires(Scope.DATASET_READ)])
    async def relation_list(
        self,
        node: str,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        target: Annotated[str, Parameter(description="Compares one column with every other one")] = "",
    ) -> s.RelationList:
        """How strongly the columns of a dataset go together, pair by pair or for one target."""
        wanted = exploration("relations", node=node, target=target)
        found = await task_run(db_session, current_project, env, "explore", exploration=wanted)
        return msgspec.convert(found, s.RelationList)
