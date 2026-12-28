from typing import Annotated, Literal

from litestar import Controller, get
from litestar.concurrency import sync_to_thread
from litestar.params import Parameter
from litestar.response import Stream

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.domain.runs import schemas as s
from datenstrecke.server.domain.runs.queries.checks import check_history, checks_latest
from datenstrecke.server.domain.runs.queries.datasets import dataset_read, manifest_current
from datenstrecke.server.domain.runs.queries.exports import EXPORTS, snapshot_export
from datenstrecke.server.domain.runs.queries.nodes import node_states
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.openapi import file_answer
from datenstrecke.server.lib.params import Environment


class NodeController(Controller):
    """What an environment holds."""

    path = "/projects/{project:str}"
    tags = ["runs"]

    @get("/nodes", guards=[Requires(Scope.DATASET_READ)])
    async def node_list(self, env: Environment, current_project: m.Project, db_session: Session) -> s.NodeList:
        """What an environment holds for every dataset and transform. Whether it is stale comes from the check."""
        definition = await definition_get(current_project, m.branch_of(env))
        return s.NodeList(await node_states(db_session, current_project, env, definition))

    @get("/nodes/{node:str}", guards=[Requires(Scope.DATASET_READ)])
    async def node_get(self, node: str, env: Environment, current_project: m.Project, db_session: Session) -> s.Dataset:
        """One dataset: its current snapshot with statistics, its history, its checks and its lineage."""
        return await dataset_read(db_session, current_project, env, node)

    @get(
        "/nodes/{node:str}/data",
        guards=[Requires(Scope.DATASET_EXPORT)],
        audited=True,
        answer=file_answer(*EXPORTS.values()),
    )
    async def node_export(
        self,
        node: str,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        file: Annotated[Literal["parquet", "csv", "xlsx"], Parameter(description="The type of the file")] = "parquet",
    ) -> Stream:
        """Download the current snapshot of a dataset as Parquet, CSV or Excel."""
        manifest = await manifest_current(db_session, current_project, env, node)
        if manifest is None or manifest.output is None:
            raise ApplicationError(f"{node} has no rows in {env}", code="no_snapshot")
        chunks = await sync_to_thread(snapshot_export, current_project.slug, manifest, file)
        name = {"Content-Disposition": f'attachment; filename="{node}.{file}"'}
        return Stream(chunks, media_type=EXPORTS[file], headers=name)

    @get("/checks", guards=[Requires(Scope.DATASET_READ)])
    async def check_list(
        self,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        days: Annotated[int, Parameter(ge=1, le=365, description="How far back the history goes")] = 30,
    ) -> s.CheckList:
        """The current result of every check, and the results of the last days."""
        definition = await definition_get(current_project, m.branch_of(env))
        latest = await checks_latest(db_session, current_project, env)
        return s.CheckList(
            current=[check for name in definition.datasets for check in latest.get(name, [])],
            history=await check_history(db_session, current_project, env, days=days),
        )
