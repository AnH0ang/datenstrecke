from uuid import UUID

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import Base, now
from datenstrecke.server.db.types import Moment, owned


class BrowserSession(Base):
    """Somebody who is signed in to the Studio. The cookie holds the key, and the database only its digest."""

    __tablename__ = "users_session"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = owned("users_user.id", index=True)
    created_at: Mapped[Moment] = mapped_column(default=now)
    expires_at: Mapped[Moment] = mapped_column(index=True)
