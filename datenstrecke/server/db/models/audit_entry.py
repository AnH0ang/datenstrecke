from typing import Literal

from sqlalchemy import BigInteger, Identity, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import Base, now
from datenstrecke.server.db.types import Moment

Outcome = Literal["allowed", "denied", "failed"]


class AuditEntry(Base):
    """Append-only. Names are copied, so an entry outlives what it is about."""

    __tablename__ = "access_auditentry"
    __table_args__ = (
        Index("audit_newest", "created_at", "id"),
        Index("audit_newest_of_project", "project", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[Moment] = mapped_column(default=now)
    principal: Mapped[str] = mapped_column(String(254))
    token: Mapped[str] = mapped_column(String(64), default="")
    operation: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(64), default="")
    project: Mapped[str] = mapped_column(String(64), default="")
    environment: Mapped[str] = mapped_column(String(128), default="")
    target: Mapped[str] = mapped_column(String(300), default="")
    outcome: Mapped[Outcome] = mapped_column(String(16), default="allowed")
    request_id: Mapped[str] = mapped_column(String(64), default="")
