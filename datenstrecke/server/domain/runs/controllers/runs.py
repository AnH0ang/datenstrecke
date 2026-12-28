from typing import Annotated, Literal
from uuid import UUID

from litestar import Controller, Request, get
from litestar.di import Provide
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires, permission_check
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.runs import schemas as s
from datenstrecke.server.domain.runs.queries.runs import log_find, run_find, run_read, runs_find
from datenstrecke.server.domain.runs.services.approvals import ApprovalService
from datenstrecke.server.domain.runs.services.publishing import branch_publish
from datenstrecke.server.domain.runs.services.runs import RunService
from datenstrecke.server.lib.pagination import Cursor, Limit, page_read
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


class RunController(Controller):
    path = "/projects/{project:str}"
    tags = ["runs"]
    dependencies = {
        "runs": Provide(RunService, sync_to_thread=False),
        "approvals": Provide(ApprovalService, sync_to_thread=False),
    }

    @get("/runs", guards=[Requires(Scope.RUN_READ)])
    async def run_list(
        self,
        request: Request,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        status: Annotated[str, Parameter(description="One or more, separated by commas")] = "",
        starter: Literal["", "person", "trigger"] = "",
        node: Annotated[str, Parameter(description="A transform or a dataset")] = "",
        trigger: str = "",
        cursor: Cursor = "",
        limit: Limit = 50,
    ) -> s.RunPage:
        """The runs of an environment, newest first, each with how many of its steps are done."""
        found = runs_find(current_project, env, status=status, starter=starter, node=node, trigger=trigger)
        return await page_read(db_session, found, m.Run, s.RunPage, request=request, cursor=cursor, limit=limit)

    # A build reads and writes with the credentials of the project's connections.
    @post("/build", guards=[Requires(Scope.FLOW_RUN, Scope.CONNECTION_USE)])
    async def run_create(
        self,
        data: s.RunInput,
        env: Environment,
        current_project: m.Project,
        runs: RunService,
        principal: Principal,
        db_session: Session,
    ) -> s.Run:
        """Start a build in an environment. Without targets, it takes everything but what runs only on request."""
        run = await runs.ask(
            current_project,
            env,
            actor=principal.user,
            targets=data.targets,
            include=data.include,
            force=data.force,
            params=data.params,
            run_date=data.run_date,
        )
        await db_session.commit()
        return s.Run.of(run)

    @get("/runs/{run:uuid}", guards=[Requires(Scope.RUN_READ)])
    async def run_get(
        self, run: UUID, env: Environment, current_project: m.Project, db_session: Session
    ) -> s.RunDetail:
        """One run with its steps, checks and approvals, and how long the last build of each step took."""
        return await run_read(db_session, current_project, env, run)

    @get("/runs/{run:uuid}/logs", guards=[Requires(Scope.RUN_READ)])
    async def log_list(
        self,
        run: UUID,
        env: Environment,
        node: Annotated[str, Parameter(description="A step of the run")],
        current_project: m.Project,
        db_session: Session,
        after: Annotated[int, Parameter(ge=0, description="The cursor of the last answer")] = 0,
    ) -> s.Log:
        """Log text of one step after a cursor."""
        return await log_find(db_session, current_project, env, run, node, after)

    @post("/runs/{run:uuid}/cancel", guards=[Requires(Scope.RUN_CANCEL)])
    async def run_cancel(
        self, run: UUID, env: Environment, current_project: m.Project, runs: RunService, db_session: Session
    ) -> s.Run:
        """Stop a run that is queued or running. The answer can come before the run has stopped."""
        found = await run_find(db_session, current_project, env, run)
        await runs.cancel(found)
        return s.Run.of(found)

    @post("/runs/{run:uuid}/approvals/{node:str}", guards=[Requires(Scope.RUN_APPROVE)])
    async def approval_decide(
        self,
        run: UUID,
        node: str,
        data: s.ApprovalInput,
        env: Environment,
        current_project: m.Project,
        approvals: ApprovalService,
        principal: Principal,
        db_session: Session,
    ) -> s.ApprovalDecided:
        """Approve or reject the new snapshot of a dataset, which a run waits for. A rejection fails the step."""
        found = await run_find(db_session, current_project, env, run)
        return s.ApprovalDecided.of(await approvals.decide(found, node, data, actor=principal.user))

    @post("/merges", guards=[Requires(Scope.FLOW_PUBLISH)])
    async def branch_publish(
        self, data: s.PublishInput, current_project: m.Project, principal: Principal, db_session: Session
    ) -> s.Published:
        """Merge a branch into `main`, after its flow tests and its check with the connections of `prod` pass."""
        if data.build:
            for scope in (Scope.FLOW_RUN, Scope.CONNECTION_USE):
                permission_check(principal, scope, current_project.slug, m.PROD)
        commit, run = await branch_publish(
            db_session, current_project, data.branch, build=data.build, actor=principal.user
        )
        await db_session.commit()
        return s.Published(commit, run.id if run else None)
