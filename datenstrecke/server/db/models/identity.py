from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Identity as Counter
from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import Base, now
from datenstrecke.server.db.types import JsonDict, Moment, owned

if TYPE_CHECKING:
    from datenstrecke.server.db.models.user import User


class Identity(Base):
    """Who a user is at a provider, such as Google."""

    __tablename__ = "users_identity"
    __table_args__ = (UniqueConstraint("provider", "uid", name="identity_key"),)

    id: Mapped[int] = mapped_column(Integer, Counter(), primary_key=True)
    provider: Mapped[str] = mapped_column(String(200))
    uid: Mapped[str] = mapped_column(String(191))
    extra_data: Mapped[JsonDict]
    """What the provider said at the last sign-in."""
    user_id: Mapped[UUID] = owned("users_user.id", index=True)
    date_joined: Mapped[Moment] = mapped_column(default=now)
    last_login: Mapped[Moment] = mapped_column(default=now)

    user: Mapped[User] = relationship(lazy="raise")
