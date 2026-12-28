from collections.abc import Callable
from typing import Any
from uuid import UUID

from temporalio import activity

from datenstrecke.server import config
from datenstrecke.server.domain.notebooks import serving
from datenstrecke.server.integrations.temporal import beating


@activity.defn
async def notebook_serve(session_id: str) -> str:
    async with beating(), config.alchemy.open() as session:
        return await serving.notebook_serve(session, UUID(session_id))


ACTIVITIES: list[Callable[..., Any]] = [notebook_serve]
