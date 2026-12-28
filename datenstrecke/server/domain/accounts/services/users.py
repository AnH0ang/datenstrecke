import re

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import delete, select
from sqlalchemy.orm import undefer

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.accounts.passwords import password_check
from datenstrecke.server.domain.accounts.providers import sign_up_open
from datenstrecke.server.lib.crypt import decoy, password_hash, password_outdated, password_verify
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


class UserService(BaseService[m.User], model=m.User):
    """People, and the service accounts of projects."""

    async def people(self) -> list[m.User]:
        found = select(m.User).where(m.User.kind == "person", m.User.is_active).order_by(m.User.email)
        return list(await self.session.scalars(found))

    async def service_accounts(self, project: m.Project) -> list[m.User]:
        found = select(m.User).where(m.User.kind == "service", m.User.project_id == project.id, m.User.is_active)
        return list(await self.session.scalars(found.order_by(m.User.first_name)))

    async def add_person(
        self, *, email: str, name: str = "", password: str | None = None, username: str = ""
    ) -> m.User:
        first, _, last = name.partition(" ")
        email = email.lower()
        username = (username or email).lower()
        if len(username) > 150 or (email and not re.fullmatch(r"[^@\s]+@[^@\s]+", email)):
            raise ApplicationError(f"{email} is no e-mail address", attr="email")
        if await self.exists(username=username):
            raise ApplicationError(f"There is an account for {username} already", code="unique", attr="email")
        user = m.User(
            username=username,
            email=email,
            first_name=first[:150],
            last_name=last[:150],
            password=await sync_to_thread(password_hash, password),
        )
        await self.save(user)
        logger.info("user created", user=str(user.id))
        return user

    async def sign_up(self, *, name: str, email: str, password: str) -> m.User:
        """The account sees no project until somebody gives it a role."""
        if not sign_up_open():
            raise ApplicationError("Accounts come from the identity provider", code="sign_up_closed")
        password_check(password)
        return await self.add_person(name=name, email=email, password=password)

    async def recognize(self, *, email: str, password: str) -> m.User | None:
        """The person with an address and a password, if both are right."""
        user = await self.session.scalar(
            select(m.User).where(m.User.username == email.lower()).options(undefer(m.User.password))
        )
        stored = user.password if user else await sync_to_thread(decoy)
        right = await sync_to_thread(password_verify, password, stored)
        if user is None or not right or not user.is_active or user.kind != "person":
            return None
        if password_outdated(stored):
            user.password = await sync_to_thread(password_hash, password)
        return user

    async def password_set(self, user: m.User, password: str | None) -> None:
        """A new password, or none. Everybody who is signed in to the account has to sign in again."""
        user.password = await sync_to_thread(password_hash, password)
        await self.save(user)
        await self.session.execute(delete(m.BrowserSession).where(m.BrowserSession.user_id == user.id))

    async def add_service_account(self, project: m.Project, name: str) -> m.User:
        slug = re.sub(r"[-\s]+", "-", re.sub(r"[^\w\s-]", "", name.lower())).strip("-_")
        username = f"{project.slug}+{slug}"
        if not slug:
            raise ApplicationError("Use a letter or a digit in the name", attr="name")
        if await self.exists(username=username):
            raise ApplicationError(f"There is an account {name} already", code="unique", attr="name")
        account = m.User(
            username=username, first_name=name, kind="service", project_id=project.id, password=password_hash(None)
        )
        return await self.save(account)

    async def remove_service_account(self, user: m.User) -> None:
        """Runs keep their starter, so the account is switched off and loses its tokens and roles."""
        if user.built_in:
            raise ApplicationError("Triggers need this account", code="built_in_account")
        await self.session.execute(delete(m.Token).where(m.Token.user_id == user.id))
        await self.session.execute(delete(m.RoleBinding).where(m.RoleBinding.user_id == user.id))
        user.is_active = False
        await self.save(user)

    async def activate(self, user: m.User, active: bool) -> None:
        """An account that is switched off can do nothing, and keeps its roles for later."""
        user.is_active = active
        await self.save(user)
        logger.info("user switched", user=str(user.id), active=active)
