from sqlalchemy import select
from sqlalchemy.orm import joinedload

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.access.services.bindings import RoleBindingService
from datenstrecke.server.domain.accounts.providers import BaseProvider, Person
from datenstrecke.server.domain.accounts.services.groups import GroupService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService
from datenstrecke.server.settings import settings_get


class IdentityService(BaseService[m.Identity], model=m.Identity):
    """Which account belongs to whom at a provider."""

    async def sign_in(self, provider: BaseProvider, person: Person) -> m.User:
        """The account of somebody who comes back from a provider. A new one is made if need be."""
        identity = await self.get_one_or_none(provider=provider.id, uid=person.uid, load=[joinedload(m.Identity.user)])
        if identity is None:
            user = await self.added(person) or await self.made(provider, person)
            identity = m.Identity(provider=provider.id, uid=person.uid, user=user)
        identity.extra_data, identity.last_login = person.claims, now()
        await self.save(identity)
        if not identity.user.is_active:
            raise ApplicationError("The account is switched off", code="inactive")
        await self.claims_apply(identity.user, provider, person)
        return identity.user

    async def added(self, person: Person) -> m.User | None:
        """The account that was added by a verified address, before its owner came."""
        user = await self.session.scalar(
            select(m.User).where(m.User.email.in_(person.verified), m.User.kind == "person").limit(1)
        )
        if user:
            # Somebody else may have signed up with the address, and must not keep a way in.
            await UserService(self.session).password_set(user, None)
        return user

    async def made(self, provider: BaseProvider, person: Person) -> m.User:
        # Members are added by their address. At a public provider, anybody could claim to have it.
        if not provider.company and person.email not in person.verified:
            raise ApplicationError(f"{provider.name} has not checked the address", code="unverified")
        users = UserService(self.session)
        return await users.add_person(email=person.email, name=person.name, username=person.email or person.uid)

    async def claims_apply(self, user: m.User, provider: BaseProvider, person: Person) -> None:
        """What a provider says about a person: the groups, and who the administrator is."""
        settings = settings_get()
        groups = person.claims.get(settings.oidc.group_claim)
        # Anybody can make a group with any name at a public provider, and GitLab sends them along.
        if provider.company and isinstance(groups, list):
            await GroupService(self.session).sync(user, [str(name) for name in groups])
        if settings.server.admin_email.lower() in person.verified:
            await RoleBindingService(self.session).make_administrator(user)
