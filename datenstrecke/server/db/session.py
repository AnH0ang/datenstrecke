from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

WAITING = "after_commit"


class Session(AsyncSession):
    """A session of SQLAlchemy that can hold work back until its changes are in the database."""

    def after_commit(self, work: Callable[[], Awaitable[Any]]) -> None:
        """For what leaves the database, such as the start of a workflow. It never runs when the changes are undone."""
        self.info.setdefault(WAITING, []).append(work)

    async def commit(self) -> None:
        await super().commit()
        for work in self.info.pop(WAITING, []):
            await work()

    async def rollback(self) -> None:
        self.info.pop(WAITING, None)
        await super().rollback()
