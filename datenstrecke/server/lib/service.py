"""What every service has in common."""

from typing import Any

from advanced_alchemy.exceptions import NotFoundError as NothingFound
from advanced_alchemy.repository import SQLAlchemyAsyncRepository
from advanced_alchemy.service import SQLAlchemyAsyncRepositoryService

from datenstrecke.server.db.base import Base
from datenstrecke.server.db.session import Session
from datenstrecke.server.lib.exceptions import NotFoundError


class BaseService[M: Base](SQLAlchemyAsyncRepositoryService[M, SQLAlchemyAsyncRepository[M]]):
    """Reads and writes one kind of row, and holds the rules about it.

    A service never commits, unless it says so. Whoever calls it does, once everything that belongs together is done:
    the handler of a request, an activity of a worker, or a command.
    """

    def __init_subclass__(cls, *, model: type[Any], **options: Any) -> None:
        super().__init_subclass__(**options)
        cls.repository_type = type("Repository", (SQLAlchemyAsyncRepository,), {"model_type": model})

    def __init__(self, db_session: Session) -> None:
        super().__init__(db_session, auto_refresh=False)
        self.session = db_session

    async def get_one(self, *filters: Any, **options: Any) -> M:
        """The row that fits, or an error that the API answers with 404."""
        try:
            return await super().get_one(*filters, **options)
        except NothingFound as error:
            raise NotFoundError from error

    async def save(self, row: M) -> M:
        """Write a new row, or what has changed in one. An error of the database then has a place where it happened."""
        self.session.add(row)
        await self.session.flush()
        return row
