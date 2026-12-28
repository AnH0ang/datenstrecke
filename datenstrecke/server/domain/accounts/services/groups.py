import structlog
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from datenstrecke.server.db import models as m
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


class GroupService(BaseService[m.Group], model=m.Group):
    """The groups of the identity provider."""

    async def every(self) -> list[m.Group]:
        return list(await self.session.scalars(select(m.Group).order_by(m.Group.id)))

    async def names_of(self, user: m.User) -> list[str]:
        members = select(m.Group.name).join(m.membership).where(m.membership.c.user_id == user.id)
        return list(await self.session.scalars(members.order_by(m.Group.name)))

    async def ensure(self, name: str) -> m.Group:
        """The group with a name. It is made when there is none, also before anybody of it has signed in."""
        if not 0 < len(name) <= 150:
            raise ApplicationError("The name of a group has 150 characters at most", attr="principal")
        # Two people of a new group can sign in at once, so the database decides who makes it.
        await self.session.execute(insert(m.Group).values(name=name).on_conflict_do_nothing())
        return await self.get_one(name=name)

    async def sync(self, user: m.User, names: list[str]) -> None:
        """The groups of a person are those of the identity provider, at each sign-in."""
        before, after = set(await self.names_of(user)), set(names)
        if before == after:
            return
        groups = [await self.ensure(name) for name in sorted(after - before)]
        if groups:
            values = [{"user_id": user.id, "group_id": group.id} for group in groups]
            await self.session.execute(insert(m.membership).values(values).on_conflict_do_nothing())
        left = select(m.Group.id).where(m.Group.name.in_(before - after))
        await self.session.execute(
            delete(m.membership).where(m.membership.c.user_id == user.id, m.membership.c.group_id.in_(left))
        )
        logger.info("groups changed", user=str(user.id), added=sorted(after - before), removed=sorted(before - after))
