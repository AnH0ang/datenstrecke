import msgspec
from litestar import Controller, get
from litestar.concurrency import sync_to_thread

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.flows import queries
from datenstrecke.server.domain.flows import schemas as s
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.lib.params import Environment, Ref
from datenstrecke.server.lib.routes import post


class GraphController(Controller):
    """What the files say, without looking at data."""

    path = "/projects/{project:str}"
    tags = ["flows"]
    guards = [Requires(Scope.FLOW_READ)]

    @get("/graph")
    async def graph_get(self, current_project: m.Project, ref: Ref = m.MAIN) -> s.Graph:
        """The datasets and transforms of a branch or commit, with the problems that show without looking at data."""
        return msgspec.convert(await sync_to_thread(queries.graph_get, current_project.slug, ref), s.Graph)

    @get("/steps")
    async def step_list(self, current_project: m.Project, ref: Ref = m.MAIN) -> s.StepList:
        """The Python functions that a transform can run, read from their source text."""
        definition = await definition_get(current_project, ref)
        return s.StepList([s.StepFunction.of(function) for function in definition.functions.values()])

    @post("/code", audited=False)
    async def code_get(self, data: s.CodeInput, env: Environment, current_project: m.Project) -> s.Code:
        """A query or sql transform as Polars code."""
        return s.Code(await sync_to_thread(queries.code_get, current_project.slug, env, data.node, data.overrides))
