import pytest
from sqlalchemy import func, select, update

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import principal_of
from datenstrecke.server.domain.access.schemas import RoleInput
from datenstrecke.server.domain.access.scopes import PRESET_ROLES
from datenstrecke.server.domain.access.services.roles import RoleService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import posted, problem


@pytest.fixture
def roles(db_session):
    return RoleService(db_session)


async def test_preset_roles_follow_the_version(db_session, roles, make):
    await db_session.execute(update(m.Role).where(m.Role.name == "viewer").values(scopes=["*"]))
    await roles.setup()
    viewer = await make.role("viewer")
    await db_session.refresh(viewer)
    assert viewer.scopes == PRESET_ROLES["viewer"][1]
    presets = select(func.count()).select_from(m.Role).where(m.Role.preset)
    assert await db_session.scalar(presets) == len(PRESET_ROLES)


async def test_roles_of_the_instance_are_listed_on_request(roles):
    names = {role.name for role in await roles.offered()}
    assert {"viewer", "admin"} <= names
    assert names.isdisjoint({"trigger", "instance-admin", "project-creator"})
    assert {role.name for role in await roles.offered(instance=True)} - names == {"instance-admin", "project-creator"}


async def test_a_custom_role_can_be_changed(db_session, roles, owner):
    actor = await principal_of(db_session, owner)
    role = await roles.define(RoleInput("lead", ["flow:read"]), actor=actor)
    changed = await roles.define(RoleInput("lead", ["flow:*"], "Leads"), actor=actor, role=role)
    assert (changed.id, changed.description, changed.scopes) == (role.id, "Leads", ["flow:*"])
    with pytest.raises(ApplicationError, match="There is a role lead already"):
        await roles.define(RoleInput("lead", ["flow:*"]), actor=actor)


async def test_bad_roles_are_refused(db_session, roles, owner, make):
    actor = await principal_of(db_session, owner)
    with pytest.raises(ApplicationError, match="Preset"):
        await roles.define(RoleInput("viewer", ["*"]), actor=actor, role=await make.role("viewer"))
    with pytest.raises(ApplicationError, match="Unknown scope flow:fly"):
        await roles.define(RoleInput("pilot", ["flow:fly"]), actor=actor)


async def test_a_role_is_deleted_once_nobody_holds_it(db_session, roles, owner, make):
    role = await roles.define(RoleInput("lead", ["flow:read"]), actor=await principal_of(db_session, owner))
    binding = await make.binding(await make.user(), role="lead")
    with pytest.raises(ApplicationError, match="still in use"):
        await roles.remove(role)
    await db_session.delete(binding)
    await roles.remove(role)
    assert not await roles.exists(name="lead")
    with pytest.raises(ApplicationError, match="cannot be deleted"):
        await roles.remove(await make.role("viewer"))


async def test_roles_are_defined_over_the_api(owner, client_of):
    client = await client_of(owner)
    made = await posted(client, "/roles/create", name="lead", scopes=["flow:read"])
    assert (made["preset"], made["instance"]) == (False, False)
    changed = await posted(client, f"/roles/{made['id']}/update", name="lead", scopes=["project:create"])
    assert changed["instance"]
    assert "lead" in {role["name"] for role in (await client.get("/roles")).json()["roles"]}
    assert await posted(client, f"/roles/{made['id']}/delete") == {"deleted": True}
    assert problem(await client.post(f"/roles/{made['id']}/delete")) == (404, "not_found")
    assert problem(await client.post("/roles/create", json={"name": "a b", "scopes": ["*"]})) == (400, "invalid")
