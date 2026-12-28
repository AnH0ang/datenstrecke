from typing import Any

from sqlalchemy import select

from datenstrecke.engine.flow import Trigger as Definition
from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.domain.projects.schemas import LastRun
from datenstrecke.server.domain.runs.schemas import Trigger, TriggerList
from datenstrecke.server.integrations import temporal
from datenstrecke.server.lib.exceptions import ApplicationError


def schedule_id(project: m.Project, name: str = "") -> str:
    """How the schedule of a trigger is called in Temporal. Without a name, the prefix of all of them."""
    return f"trigger:{project.slug}:{name}"


async def triggers_get(project: m.Project) -> dict[str, Definition]:
    """The triggers in the manifest on `main`."""
    manifest = (await definition_get(project, m.MAIN)).manifest
    return manifest.triggers if manifest else {}


async def triggers_paused(session: Session, project: m.Project) -> set[str]:
    found = select(m.TriggerState.name).where(m.TriggerState.project_id == project.id, m.TriggerState.paused)
    return set(await session.scalars(found))


async def triggers_read(session: Session, project: m.Project) -> TriggerList:
    """Triggers on `main`, and whether their schedules could be read."""
    triggers = await triggers_get(project)
    if not triggers:
        return TriggerList([], True)
    paused = await triggers_paused(session, project)
    rows = await session.execute(
        select(m.Run.id, m.Run.status, m.Run.created_at, m.Run.finished_at, m.Run.trigger)
        .where(m.Run.project_id == project.id, m.Run.environment == m.PROD, m.Run.trigger.in_(triggers))
        .distinct(m.Run.trigger)
        .order_by(m.Run.trigger, m.Run.created_at.desc())
    )
    last = {row.trigger: LastRun.of(row) for row in rows}
    # Nobody needs the database while Temporal answers.
    await session.commit()
    following: dict[str, Any] = {}
    try:
        following, online = await temporal.schedule_list(schedule_id(project)), True
    except ApplicationError:
        online = False
    return TriggerList(
        [
            Trigger(
                name=name,
                cron=trigger.cron,
                timezone=trigger.timezone,
                build=list(trigger.build),
                params={key: str(value) for key, value in trigger.params.items()},
                paused=name in paused,
                next_run_at=None if name in paused else following.get(schedule_id(project, name)),
                last_run=last.get(name),
            )
            for name, trigger in triggers.items()
        ],
        online,
    )
