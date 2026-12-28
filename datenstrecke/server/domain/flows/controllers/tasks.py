from typing import Annotated

import msgspec
from litestar import Controller, Request, Response
from litestar.params import Parameter

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.audit import audit_target
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.flows import schemas as s
from datenstrecke.server.domain.flows.guards import overrides_allowed
from datenstrecke.server.domain.flows.queries import overrides_check
from datenstrecke.server.domain.flows.tasks import rows_run, task_run
from datenstrecke.server.domain.projects.definitions import environment_commit
from datenstrecke.server.domain.runs.queries.durations import durations_usual
from datenstrecke.server.lib.arrow import ARROW, rows_answer
from datenstrecke.server.lib.openapi import file_answer
from datenstrecke.server.lib.params import Environment
from datenstrecke.server.lib.routes import post


class TaskController(Controller):
    """What needs the sources, the connections or the Python code of a project. A worker answers it."""

    path = "/projects/{project:str}"
    tags = ["flows"]

    @post("/check", guards=[Requires(Scope.DATASET_READ)], audited=False)
    async def check_run(
        self,
        data: s.CheckInput,
        env: Environment,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> s.Check:
        """Diagnostics, derived schemas and the state of every step, for the files as they are being edited."""
        await overrides_allowed(principal, current_project, env, data.overrides)
        found = await task_run(db_session, current_project, env, "inspect", overrides=overrides_check(data.overrides))
        return msgspec.convert(found, s.Check)

    @post("/plan", guards=[Requires(Scope.RUN_READ)], audited=False)
    async def plan_create(
        self,
        data: s.PlanInput,
        env: Environment,
        current_project: m.Project,
        db_session: Session,
        ref: Annotated[str, Parameter(description="Branch or commit. That of env when omitted")] = "",
    ) -> s.Plan:
        """Plan a build without running it."""
        day = {"run_date": data.run_date.isoformat()} if data.run_date else {}
        plan = await task_run(
            db_session,
            current_project,
            env,
            "plan",
            commit=ref or await environment_commit(current_project, env),
            targets=data.targets,
            force=data.force,
            params=data.params,
            **day,
        )
        found = msgspec.convert(plan, s.Plan)
        usual = await durations_usual(db_session, current_project, [step.node for step in found.steps])
        for step in found.steps:
            step.usual_duration = usual.get(step.node)
        return found

    @post("/preview", guards=[Requires(Scope.DATASET_PREVIEW)], answer=file_answer(ARROW))
    async def preview_create(
        self,
        request: Request,
        data: s.PreviewInput,
        env: Environment,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> Response[bytes]:
        """Rows of a dataset, or of what a transform would write, as an Arrow stream.

        The header `X-Preview` holds what is known about them.
        """
        audit_target(request, data.node)
        await overrides_allowed(principal, current_project, env, data.overrides)
        answer, rows = await rows_run(
            db_session,
            current_project,
            env,
            "preview",
            overrides=overrides_check(data.overrides),
            preview=data.request(),
            params=data.params,
        )
        return rows_answer(answer, rows)

    @post("/profile", guards=[Requires(Scope.DATASET_PREVIEW)])
    async def profile_run(
        self,
        request: Request,
        data: s.ProfileInput,
        env: Environment,
        current_project: m.Project,
        principal: Principal,
        db_session: Session,
    ) -> s.Profile:
        """What the columns of a preview hold, and the steps that fit them. It takes what the preview takes."""
        audit_target(request, data.node)
        await overrides_allowed(principal, current_project, env, data.overrides)
        found = await task_run(
            db_session,
            current_project,
            env,
            "profile",
            overrides=overrides_check(data.overrides),
            preview=data.request(),
            params=data.params,
        )
        return msgspec.convert(found, s.Profile)

    @post("/tests", guards=[Requires(Scope.FLOW_RUN)])
    async def test_run(self, env: Environment, current_project: m.Project, db_session: Session) -> s.FlowTestList:
        """Run the flow tests of a branch against their fixtures."""
        return msgspec.convert(await task_run(db_session, current_project, env, "test"), s.FlowTestList)
