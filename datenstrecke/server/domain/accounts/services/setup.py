from sqlalchemy import select
from sqlalchemy.orm import undefer

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.services.bindings import RoleBindingService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.crypt import password_verify


async def administrator_setup(session: Session, *, email: str, password: str) -> m.User:
    """The administrator that the operator configured. The configured password wins over any other."""
    users = UserService(session)
    user = await session.scalar(
        select(m.User).where(m.User.email == email.lower(), m.User.kind == "person").options(undefer(m.User.password))
    )
    if user is None:
        user = await users.add_person(email=email, password=password)
    elif not password_verify(password, user.password):
        # Somebody else may have signed up with the address. This ends their sessions as well.
        await users.password_set(user, password)
    await RoleBindingService(session).make_administrator(user)
    return user
