from uuid import UUID

from litestar import Controller, get
from litestar.di import Provide

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.accounts import schemas as s
from datenstrecke.server.domain.accounts.controllers.tokens import shown
from datenstrecke.server.domain.accounts.services.tokens import TokenService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.routes import post
from datenstrecke.server.lib.schema import Deleted


class ServiceAccountController(Controller):
    """Accounts for machines, which belong to a project."""

    path = "/projects/{project:str}"
    tags = ["authentication"]
    dependencies = {
        "users": Provide(UserService, sync_to_thread=False),
        "tokens": Provide(TokenService, sync_to_thread=False),
    }

    @get("/service-accounts", guards=[Requires(Scope.MEMBER_READ)])
    async def service_account_list(
        self, current_project: m.Project, users: UserService, tokens: TokenService
    ) -> s.ServiceAccountList:
        """The service accounts of a project, and their tokens without the secrets."""
        accounts = [
            s.ServiceAccount(account.id, account.label, account.built_in, account.date_joined)
            for account in await users.service_accounts(current_project)
        ]
        return s.ServiceAccountList(
            accounts, [shown(token) for token in await tokens.of_service_accounts(current_project)]
        )

    @post("/service-accounts/create", guards=[Requires(Scope.TOKEN_WRITE)])
    async def service_account_create(
        self, data: s.ServiceAccountInput, current_project: m.Project, users: UserService, db_session: Session
    ) -> s.ServiceAccountCreated:
        """Create an account for a machine that works in a project. It can do nothing until it is given a role."""
        account = await users.add_service_account(current_project, data.name)
        await db_session.commit()
        return s.ServiceAccountCreated(account.id, account.label)

    @post("/service-accounts/{account:uuid}/delete", guards=[Requires(Scope.TOKEN_WRITE)])
    async def service_account_delete(
        self, account: UUID, current_project: m.Project, users: UserService, db_session: Session
    ) -> Deleted:
        """Switch a service account off, and delete its tokens and roles. The one that triggers run as has to stay."""
        await users.remove_service_account(await users.get_one(id=account, project_id=current_project.id))
        await db_session.commit()
        return Deleted()

    @post("/service-accounts/{account:uuid}/tokens", guards=[Requires(Scope.TOKEN_WRITE)])
    async def service_token_create(
        self,
        account: UUID,
        data: s.ServiceTokenInput,
        current_project: m.Project,
        users: UserService,
        tokens: TokenService,
        db_session: Session,
    ) -> s.TokenCreated:
        """Create a token for a service account, with scopes that the account holds. Only this answer has the secret."""
        owner = await users.get_one(id=account, project_id=current_project.id)
        token, secret = await tokens.issue(
            owner=owner, project=current_project, name=data.name, scopes=data.scopes, days=data.days
        )
        await db_session.commit()
        return s.TokenCreated(shown(token), secret)

    @post("/tokens/{token:uuid}/revoke", guards=[Requires(Scope.TOKEN_WRITE)])
    async def service_token_revoke(
        self, token: UUID, current_project: m.Project, tokens: TokenService, db_session: Session
    ) -> s.Revoked:
        """Revoke a token of a service account, which stops working at once."""
        found = await tokens.get_one(
            m.Token.id == token, m.Token.project_id == current_project.id, m.Token.user.has(m.User.kind == "service")
        )
        await tokens.revoke(found)
        await db_session.commit()
        return s.Revoked()
