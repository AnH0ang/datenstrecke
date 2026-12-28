"""What the workflows ask a worker to do. Each one is a call of a service, in a session of its own."""

from collections.abc import Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from temporalio import activity

from datenstrecke.server import config
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.runs.services.approvals import ApprovalService
from datenstrecke.server.domain.runs.services.runs import RunService, Step
from datenstrecke.server.domain.runs.services.snapshots import SnapshotService
from datenstrecke.server.domain.runs.services.steps import StepService
from datenstrecke.server.domain.runs.services.triggers import TriggerService
from datenstrecke.server.integrations.temporal import beating


@activity.defn
async def run_plan(run_id: str) -> list[Step]:
    async with beating(), config.alchemy.open() as session:
        return await RunService(session).plan(UUID(run_id))


@activity.defn
async def node_execute(run_id: str, node: str) -> str:
    async with beating(), config.alchemy.open() as session:
        return await StepService(session).execute(UUID(run_id), node)


@activity.defn
async def node_fail(run_id: str, node: str, error: str) -> None:
    async with config.alchemy.open() as session:
        await StepService(session).fail(UUID(run_id), node, error)
        await session.commit()


@activity.defn
async def approval_apply(run_id: str, node: str) -> str:
    async with config.alchemy.open() as session:
        outcome = await ApprovalService(session).apply(UUID(run_id), node)
        await session.commit()
        return outcome


@activity.defn
async def run_finish(run_id: str, cancelled: bool) -> str:
    async with config.alchemy.open() as session:
        return await RunService(session).finish(UUID(run_id), cancelled=cancelled)


@activity.defn
async def trigger_fire(slug: str, name: str, scheduled_at: str) -> str | None:
    async with config.alchemy.open() as session:
        run = await TriggerService(session).fire(slug, name, datetime.fromisoformat(scheduled_at))
        await session.commit()
        return run


@activity.defn
async def snapshots_collect() -> int:
    deleted = 0
    async with config.alchemy.open() as session:
        for project in list(await session.scalars(select(m.Project))):
            deleted += await SnapshotService(session).collect(project)
            await session.commit()
    return deleted


ACTIVITIES: list[Callable[..., Any]] = [
    run_plan,
    node_execute,
    node_fail,
    approval_apply,
    run_finish,
    trigger_fire,
    snapshots_collect,
]
