from collections.abc import AsyncIterator
from typing import Any

import msgspec
from sqlalchemy import Select, or_, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.schemas import AuditEntry

TABLE = m.AuditEntry.__table__


def entries_find(*, project: str | None = None, search: str = "") -> Select[Any]:
    """The entries of a project or of everything, with a part of a principal, an operation or a target."""
    statement = select(TABLE)
    if project is not None:
        statement = statement.where(TABLE.c.project == project)
    if search:
        fields = (TABLE.c.principal, TABLE.c.operation, TABLE.c.target)
        statement = statement.where(or_(*(field.icontains(search, autoescape=True) for field in fields)))
    return statement


async def entries_export(session: Session, project: str) -> AsyncIterator[bytes]:
    """The log of a project as JSON lines, oldest entry first. It is read piece by piece, because it never ends."""
    async with session:
        rows = await session.stream(entries_find(project=project).order_by(TABLE.c.id).execution_options(yield_per=500))
        async for part in rows.partitions():
            entries = msgspec.convert(part, list[AuditEntry], from_attributes=True)
            yield b"".join(msgspec.json.encode(entry) + b"\n" for entry in entries)
