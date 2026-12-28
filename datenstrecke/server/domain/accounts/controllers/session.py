from litestar import Controller, Request, Response, get
from litestar.di import Provide
from litestar.middleware.rate_limit import RateLimitConfig

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.accounts import schemas as s
from datenstrecke.server.domain.accounts.authentication import COOKIE, session_cookie
from datenstrecke.server.domain.accounts.providers import provider_list, sign_up_open
from datenstrecke.server.domain.accounts.services.groups import GroupService
from datenstrecke.server.domain.accounts.services.sessions import BrowserSessionService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.routes import post
from datenstrecke.server.settings import settings_get

THROTTLE = RateLimitConfig(rate_limit=("hour", 100), store="throttle", set_rate_limit_headers=False)
"""Attempts to sign in and up from one address. Each process of the API counts for itself."""


async def shown(session: Session, user: m.User) -> s.SignedInUser:
    return s.SignedInUser(user.id, user.email, user.label, await GroupService(session).names_of(user))


class SessionController(Controller):
    tags = ["authentication"]
    dependencies = {
        "sessions": Provide(BrowserSessionService, sync_to_thread=False),
        "users": Provide(UserService, sync_to_thread=False),
    }

    @get("/session", public=True)
    async def session_get(self, principal: Principal | None, db_session: Session) -> s.SessionInfo:
        """Who is signed in, and how a person can sign in."""
        return s.SessionInfo(
            user=await shown(db_session, principal.user) if principal else None,
            instance_scopes=principal.scopes("", "") if principal else [],
            password_sign_in=settings_get().server.password_sign_in,
            sign_up=sign_up_open(),
            providers=[s.Provider(provider.id, provider.name, provider.url) for provider in provider_list()],
        )

    @post("/session/create", public=True, middleware=[THROTTLE.middleware])
    async def session_create(
        self, data: s.Credentials, users: UserService, sessions: BrowserSessionService, db_session: Session
    ) -> Response[s.SignedIn]:
        """Sign in with a password, where the installation allows it."""
        if not settings_get().server.password_sign_in:
            raise ApplicationError("Sign in through the identity provider", code="password_disabled")
        user = await users.recognize(email=data.email, password=data.password)
        if user is None:
            raise ApplicationError("The e-mail address or the password is wrong", code="wrong_credentials")
        key = await sessions.start(user)
        await db_session.commit()
        return Response(s.SignedIn(await shown(db_session, user)), cookies=[session_cookie(key)])

    @post("/account/create", public=True, middleware=[THROTTLE.middleware])
    async def account_create(
        self, data: s.AccountInput, users: UserService, sessions: BrowserSessionService, db_session: Session
    ) -> Response[s.SignedIn]:
        """Sign up and in with a password. The account sees no project until somebody gives it a role."""
        user = await users.sign_up(name=data.name, email=data.email, password=data.password)
        key = await sessions.start(user)
        await db_session.commit()
        return Response(s.SignedIn(await shown(db_session, user)), cookies=[session_cookie(key)])

    @post("/session/delete")
    async def session_delete(
        self, request: Request, sessions: BrowserSessionService, db_session: Session
    ) -> Response[s.SignedOut]:
        """Sign out. Other sessions and the tokens of the caller stay valid."""
        await sessions.end(request.cookies.get(COOKIE, ""))
        await db_session.commit()
        return Response(s.SignedOut(), cookies=[session_cookie("")])
