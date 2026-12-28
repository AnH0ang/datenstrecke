from uuid import UUID

from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.accounts import schemas as s
from datenstrecke.server.domain.accounts.services.tokens import TokenService
from datenstrecke.server.domain.projects.services.projects import ProjectService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.routes import post


def shown(token: m.Token) -> s.Token:
    return s.Token.of(token, owner=token.user.label, owner_id=token.user_id, project=token.project.slug)


class TokenController(Controller):
    """The personal tokens of the caller."""

    path = "/tokens"
    tags = ["authentication"]
    dependencies = {"tokens": Provide(TokenService, sync_to_thread=False)}

    @get()
    async def token_list(self, tokens: TokenService, principal: Principal) -> s.TokenList:
        """The personal tokens of the caller."""
        return s.TokenList([shown(token) for token in await tokens.of_user(principal.user)])

    @post("/create")
    async def token_create(
        self, data: s.TokenInput, tokens: TokenService, principal: Principal, db_session: Session
    ) -> s.TokenCreated:
        """Create a personal token for one project, with scopes that the caller holds there.

        Only this answer holds the secret. A token cannot create tokens, so this takes a session.
        """
        if principal.token:
            raise ApplicationError("A token cannot create tokens", code="needs_session")
        project = await ProjectService(db_session).get_one(slug=data.project)
        token, secret = await tokens.issue(
            owner=principal.user, project=project, name=data.name, scopes=data.scopes, days=data.days
        )
        await db_session.commit()
        return s.TokenCreated(shown(token), secret)

    @post("/{token:uuid}/revoke")
    async def token_revoke(
        self, token: UUID, tokens: TokenService, principal: Principal, db_session: Session
    ) -> s.Revoked:
        """Revoke a personal token of the caller, which stops working at once."""
        await tokens.revoke(await tokens.get_one(id=token, user_id=principal.user.id))
        await db_session.commit()
        return s.Revoked()
