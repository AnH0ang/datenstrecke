"""The life of a run: it is asked for, planned and finished."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import delete, select, update
from sqlalchemy.orm import joinedload

from datenstrecke.engine.durations import duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.plan import Plan, targets_resolve
from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.definitions import definition_get, environment_commit
from datenstrecke.server.domain.runs.payloads import payload_make
from datenstrecke.server.domain.runs.queries.checks import checks_warned
from datenstrecke.server.domain.runs.services.notifications import run_notify
from datenstrecke.server.integrations import repositories, temporal
from datenstrecke.server.integrations.processes import Output, nothing
from datenstrecke.server.integrations.runtime import runtime_run
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Step:
    """What the workflow knows about a step: names and times, never data."""

    node: str
    needs: list[str]
    pool: str
    retries: int
    timeout: float


class RunService(BaseService[m.Run], model=m.Run):
    async def ask(
        self,
        project: m.Project,
        environment: str,
        *,
        actor: m.User,
        targets: list[str] | None = None,
        include: list[str] | None = None,
        force: bool = False,
        params: Mapping[str, Any] | None = None,
        run_date: date | None = None,
        trigger: str = "",
    ) -> m.Run:
        """Ask for a build. `include` names what is otherwise run only on request.

        The run starts after the commit. That of a trigger is started by the workflow that asked for it.
        """
        commit = await environment_commit(project, environment)
        definition = await definition_get(project, commit)
        if definition.errors:
            first = definition.errors[0]
            raise ApplicationError(f"{first.file}:{first.line}: {first.message}", code="invalid_definition")
        chosen = targets or []
        try:
            if include:
                chosen = [*targets_resolve(definition, chosen), *include]
            targets_resolve(definition, chosen)
            if definition.manifest:
                definition.manifest.values(environment, dict(params or {}))
        except (DefinitionError, ValueError) as error:
            raise ApplicationError(str(error), code="invalid_request") from error
        run = m.Run(
            project=project,
            environment=environment,
            commit=commit,
            targets=list(dict.fromkeys(chosen)),
            params=dict(params or {}),
            run_date=run_date or now().date(),
            force=force,
            trigger=trigger,
            created_by=actor,
        )
        await self.save(run)
        if not trigger:
            self.session.after_commit(lambda: self.start(run))
        return run

    async def start(self, run: m.Run) -> None:
        try:
            await temporal.workflow_start("build", str(run.id), id=str(run.id))
        except ApplicationError as error:
            run.status, run.error, run.finished_at = "failed", error.message, now()
            await self.session.commit()
            logger.error("run could not be started", run=str(run.id), project=run.project.slug, error=error.message)
            raise
        logger.info("run started", run=str(run.id), project=run.project.slug, environment=run.environment)

    async def cancel(self, run: m.Run) -> None:
        if run.status not in m.ACTIVE:
            raise ApplicationError("The run has already ended", code="run_ended")
        await self.session.commit()
        await temporal.workflow_cancel(str(run.id))

    async def plan(self, run_id: UUID) -> list[Step]:
        """Compute and store the plan. Returns the steps that have something to do."""
        run = await self.get_one(id=run_id, load=[joinedload(m.Run.project)])
        run.status, run.started_at = "running", run.started_at or now()
        log = logger.bind(run=str(run_id), project=run.project.slug, environment=run.environment)
        try:
            plan = Plan.model_validate(await run_task(self.session, run, "plan"))
        except ApplicationError as error:
            # `finish` ends a run with an error as failed, and tells who wants to know.
            run.error = error.message[:1000]
            await self.session.commit()
            log.warning("run could not be planned", code=error.code)
            return []
        if run.trigger and not plan.work:
            # A frequent trigger is cheap: nothing is stale, so nothing is recorded.
            await self.session.delete(run)
            await self.session.commit()
            log.info("trigger had nothing to build", trigger=run.trigger)
            return []
        await self.steps_record(run, plan)
        await self.session.commit()
        working = {step.node for step in plan.work}
        log.info("run planned", steps=len(plan.steps), work=len(working))
        return [
            Step(
                node=step.node,
                needs=[need for need in step.needs if need in working],
                pool=step.pool,
                retries=step.retries,
                timeout=(duration_parse(step.timeout) if step.timeout else timedelta(hours=12)).total_seconds(),
            )
            for step in plan.work
        ]

    async def steps_record(self, run: m.Run, plan: Plan) -> None:
        settled = {"reuse": "reused", "keep": "kept", "inline": "inlined"}
        fields = {"node", "type", "outputs", "action", "fingerprint", "needs", "pool"}
        run.plan = plan.model_dump(mode="json")
        await self.session.execute(delete(m.NodeExecution).where(m.NodeExecution.run_id == run.id))
        self.session.add_all(
            m.NodeExecution(
                run_id=run.id,
                position=position,
                status=settled[step.action] if step.settled else "queued",
                reason=step.reason[:1000],
                **step.model_dump(include=fields),
            )
            for position, step in enumerate(plan.steps)
        )
        await self.session.flush()

    async def finish(self, run_id: UUID, *, cancelled: bool) -> str:
        run = await self.get_one_or_none(id=run_id, load=[joinedload(m.Run.project), joinedload(m.Run.created_by)])
        if run is None:
            return "nothing"
        if run.finished_at:
            return run.status
        broken = await self.steps_close(run, "the run was cancelled" if cancelled else "upstream failed")
        run.status = "cancelled" if cancelled else "failed" if broken or run.error else "succeeded"
        run.finished_at = now()
        await self.session.commit()
        logger.info(
            "run finished",
            run=str(run_id),
            project=run.project.slug,
            environment=run.environment,
            status=run.status,
            duration=round(run.duration or 0, 2),
        )
        if run.status == "succeeded":
            await run_notify(self.session, run, "run_succeeded")
        elif run.status == "failed":
            checks = any(step.status == "failed" and step.error.startswith("checks failed") for step in broken)
            await run_notify(self.session, run, "check_failed" if checks else "run_failed")
        if not cancelled and await checks_warned(self.session, run):
            await run_notify(self.session, run, "check_warned")
        return run.status

    async def steps_close(self, run: m.Run, reason: str) -> list[m.NodeExecution]:
        """End what has not ended. Returns the steps that failed or were skipped."""
        await self.session.execute(
            update(m.Approval)
            .where(m.Approval.run_id == run.id, m.Approval.status == "waiting")
            .values(status="expired")
        )
        steps = await self.session.scalars(
            select(m.NodeExecution)
            .where(m.NodeExecution.run_id == run.id)
            .order_by(m.NodeExecution.position)
            .execution_options(populate_existing=True)
        )
        broken: list[m.NodeExecution] = []
        names: set[str] = set()
        for step in steps:
            if step.status in ("queued", "running", "waiting"):
                step.status, step.error, step.finished_at = "skipped", reason, now()
            elif step.status == "reused" and names & set(step.needs):
                # A step that was current is skipped as well when something it reads has failed now.
                step.status, step.error = "skipped", "upstream failed"
            if step.status in ("failed", "skipped"):
                broken.append(step)
                names.add(step.node)
        await self.session.flush()
        return broken


async def run_task(session: Session, run: m.Run, task: str, output: Output = nothing, **values: Any) -> dict[str, Any]:
    """Run one task of the engine with the files, the parameters and the connections of a run."""
    payload, secrets = await payload_make(
        session,
        run.project,
        environment=run.environment,
        commit=run.commit,
        run_date=run.run_date.isoformat(),
        params=run.params,
        targets=run.targets,
        force=run.force,
        task=task,
        **values,
    )
    # A task can take hours, and nobody needs the database meanwhile.
    await session.commit()
    checkout = await sync_to_thread(repositories.checkout, run.project.slug, run.commit)
    return await runtime_run(checkout=checkout, payload=payload, secrets=secrets, output=output)
