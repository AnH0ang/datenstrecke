import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import contains_eager, joinedload

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.access.principal import Principal, principal_of, principal_read, scope_matches
from datenstrecke.server.domain.access.scopes import ENVIRONMENT_SCOPES
from datenstrecke.server.domain.access.services.roles import scopes_check
from datenstrecke.server.lib.crypt import digest
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

SHOWN = (joinedload(m.Token.user), joinedload(m.Token.project))


class TokenService(BaseService[m.Token], model=m.Token):
    """Keys for the CLI and for CI."""

    async def of_user(self, user: m.User) -> list[m.Token]:
        found = select(m.Token).where(m.Token.user_id == user.id).options(*SHOWN)
        return list(await self.session.scalars(found.order_by(m.Token.created_at.desc())))

    async def of_service_accounts(self, project: m.Project) -> list[m.Token]:
        found = select(m.Token).join(m.Token.user).where(m.Token.project_id == project.id, m.User.kind == "service")
        return list(await self.session.scalars(found.options(*SHOWN).order_by(m.Token.created_at)))

    async def issue(
        self, *, owner: m.User, project: m.Project, name: str, scopes: list[str], days: int
    ) -> tuple[m.Token, str]:
        """The token and its secret, which is shown once and stored as a digest."""
        scopes_check(scopes)
        held = (await principal_of(self.session, owner)).patterns(project.slug, "")
        for scope in scopes:
            if scope not in held and not any(scope_matches(scope, pattern) for pattern in held):
                kind = "in any environment" if scope in ENVIRONMENT_SCOPES else "here"
                raise ApplicationError(f"{owner.label} does not hold {scope} {kind}", code="grant_ceiling")
        secret = f"dst_{secrets.token_urlsafe(32)}"
        token = m.Token(
            user=owner,
            project=project,
            name=name,
            prefix=secret[:10],
            digest=digest(secret),
            scopes=scopes,
            expires_at=now() + timedelta(days=days),
        )
        return await self.save(token), secret

    async def revoke(self, token: m.Token) -> None:
        await self.session.delete(token)
        await self.session.flush()

    async def use(self, secret: str) -> Principal | None:
        """The account behind a secret, if it is still valid. Remembers when it was used last, to the minute."""
        statement = (
            select(m.User, m.Token)
            .join_from(m.Token, m.Token.user)
            .join(m.Token.project)
            .where(m.Token.digest == digest(secret), m.Token.expires_at > now(), m.User.is_active)
            .options(contains_eager(m.Token.project))
        )
        principal = await principal_read(self.session, statement)
        token = principal and principal.token
        if token and (token.last_used_at is None or token.last_used_at < now() - timedelta(minutes=1)):
            token.last_used_at = now()
            await self.session.commit()
        return principal
