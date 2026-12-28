"""Triggers are written in the manifest on `main`. Temporal keeps their schedules."""

from datetime import datetime
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.runs.queries.triggers import schedule_id, triggers_get, triggers_paused
from datenstrecke.server.domain.runs.services.runs import RunService
from datenstrecke.server.integrations import temporal
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


class TriggerService(BaseService[m.TriggerState], model=m.TriggerState):
    async def sync(self, project: m.Project) -> None:
        """Write the triggers on `main` to the schedules of Temporal."""
        triggers, paused = await triggers_get(project), await triggers_paused(self.session, project)
        await self.session.commit()
        for name, trigger in triggers.items():
            await temporal.schedule_set(
                schedule_id(project, name),
                workflow="trigger",
                args=[project.slug, name],
                cron=trigger.cron,
                timezone=trigger.timezone,
                paused=name in paused,
            )
        for known in await temporal.schedule_list(schedule_id(project)):
            if known.removeprefix(schedule_id(project)) not in triggers:
                await temporal.schedule_delete(known)

    async def pause(self, project: m.Project, name: str, *, paused: bool) -> m.TriggerState:
        if name not in await triggers_get(project):
            raise ApplicationError(f"No trigger {name} on main", code="unknown_trigger")
        state = await self.get_one_or_none(project_id=project.id, name=name) or m.TriggerState(
            project_id=project.id, name=name
        )
        state.paused = paused
        await self.save(state)
        await self.sync(project)
        return state

    async def run(self, project: m.Project, name: str, *, actor: m.User, scheduled_at: datetime | None = None) -> m.Run:
        """Create the run of a trigger: for its schedule, or now because a person asked."""
        trigger = (await triggers_get(project)).get(name)
        if trigger is None:
            raise ApplicationError(f"No trigger {name} on main", code="unknown_trigger")
        return await RunService(self.session).ask(
            project,
            m.PROD,
            actor=actor,
            targets=trigger.build,
            params={key: str(value) for key, value in trigger.params.items()},
            run_date=(scheduled_at or now()).astimezone(ZoneInfo(trigger.timezone)).date(),
            trigger=name if scheduled_at else "",
        )

    async def fire(self, slug: str, name: str, scheduled_at: datetime) -> str | None:
        """What a schedule does. The run belongs to the trigger account, never to who wrote the trigger."""
        project = await self.session.scalar(select(m.Project).where(m.Project.slug == slug))
        if project is None:
            logger.warning("trigger of a deleted project fired", project=slug, trigger=name)
            return None
        account = await self.session.scalar(select(m.User).where(m.User.username == f"{slug}+trigger"))
        assert account, "Every project has this account"
        run = await self.run(project, name, actor=account, scheduled_at=scheduled_at)
        logger.info("trigger fired", run=str(run.id), project=slug, trigger=name)
        return str(run.id)
