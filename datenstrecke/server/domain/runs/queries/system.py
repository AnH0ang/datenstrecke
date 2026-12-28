from importlib.metadata import version
from typing import Any

from sqlalchemy import BigInteger, cast, func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.runs.schemas import System
from datenstrecke.server.settings import settings_get


async def system_read(session: Session) -> System:
    """The version of the installation and what it holds."""
    runs = select(func.count()).select_from(m.Run).scalar_subquery()
    size = cast(func.coalesce(func.sum(m.Snapshot.size), 0), BigInteger)
    held: Any = (await session.execute(select(func.count(), size, runs).select_from(m.Snapshot))).one()
    snapshots, size_of_all, count = held
    # What stands before an @ in the address of a store is a password.
    store = settings_get().server.store.split("@")[-1]
    return System(version("datenstrecke"), store, snapshots, size_of_all, count)
