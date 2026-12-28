import secrets
from datetime import timedelta

from sqlalchemy import delete, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.access.audit import entry_make
from datenstrecke.server.domain.access.principal import Principal, principal_read
from datenstrecke.server.lib.crypt import digest
from datenstrecke.server.lib.service import BaseService

LASTS = timedelta(days=14)


class BrowserSessionService(BaseService[m.BrowserSession], model=m.BrowserSession):
    """Who is signed in to the Studio, and where."""

    async def start(self, user: m.User) -> str:
        """What happens at every sign-in, whatever the way. Returns the key for the cookie."""
        key = secrets.token_urlsafe(32)
        user.last_login = now()
        self.session.add_all(
            [
                user,
                m.BrowserSession(digest=digest(key), user_id=user.id, expires_at=now() + LASTS),
                entry_make(Principal(user=user, grants=[]), "sign_in"),
            ]
        )
        # Nobody else comes by here regularly, and an old row is of no use.
        await self.session.execute(delete(m.BrowserSession).where(m.BrowserSession.expires_at < now()))
        await self.session.flush()
        return key

    async def find(self, key: str) -> Principal | None:
        return await principal_read(
            self.session,
            select(m.User)
            .join(m.BrowserSession, m.BrowserSession.user_id == m.User.id)
            .where(m.BrowserSession.digest == digest(key), m.BrowserSession.expires_at > now(), m.User.is_active),
        )

    async def end(self, key: str) -> None:
        await self.session.execute(delete(m.BrowserSession).where(m.BrowserSession.digest == digest(key)))
