import pytest
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import principal_of
from datenstrecke.server.domain.access.schemas import MemberInput, RoleInput
from datenstrecke.server.domain.access.services.bindings import RoleBindingService
from datenstrecke.server.domain.access.services.roles import RoleService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.exceptions import ApplicationError, NotFoundError
from datenstrecke.server.tests.client import got, posted, problem


@pytest.fixture
def bindings(db_session):
    return RoleBindingService(db_session)


async def test_a_caller_grants_only_what_the_caller_holds(db_session, bindings, make, owner):
    project, lead = await make.project(), await make.user()
    scopes = RoleInput("lead", ["member:write", "flow:read"])
    role = await RoleService(db_session).define(scopes, actor=await principal_of(db_session, owner))
    await bindings.give(role, project=project, user=lead)
    actor = await principal_of(db_session, lead)
    for name in ("admin", "viewer"):
        with pytest.raises(ApplicationError, match="so you cannot grant it"):
            await bindings.give(await make.role(name), project=project, actor=actor, user=lead)


async def test_a_role_of_the_instance_stays_off_projects(bindings, make):
    role = await make.role("project-creator")
    with pytest.raises(ApplicationError, match="is a role of the instance"):
        await bindings.give(role, project=await make.project(), user=await make.user())
    assert (await bindings.give(role, project=None, user=await make.user())).project is None


async def test_a_service_account_stays_in_its_project(db_session, bindings, make):
    account = await UserService(db_session).add_service_account(await make.project(), "ci")
    with pytest.raises(ApplicationError, match="belongs to one project"):
        await bindings.give(await make.role("viewer"), project=await make.project(), user=account)


async def test_the_same_binding_is_made_once(bindings, make):
    values = {"project": await make.project(), "environments": "dev", "user": await make.user()}
    viewer = await make.role("viewer")
    assert await bindings.give(viewer, **values) == await bindings.give(viewer, **values)


async def test_the_last_administrator_stays(db_session, bindings, owner):
    [binding] = [item for item in await bindings.given(None) if item.user_id == owner.id]
    with pytest.raises(ApplicationError, match="last instance administrator"):
        await bindings.take(binding)


async def test_everybody_who_can_get_a_role(db_session, bindings, make):
    await make.user(first_name="Pat", email="pat@example.com")
    await make.user(first_name="Gone", is_active=False)
    await make.group("ml")
    project, users = await make.project(), UserService(db_session)
    await users.add_service_account(project, "ci")
    await users.add_service_account(await make.project(), "elsewhere")
    found = [(item.kind, item.name) for item in await bindings.candidates(project)]
    assert found == [("person", "Pat"), ("group", "ml"), ("service", "ci")]
    assert len(await bindings.candidates(None)) == 2


@pytest.fixture
def add(db_session, bindings, make, owner):
    async def call(kind, principal, role="viewer", project=None):
        chosen = await make.role(role)
        data = MemberInput(kind=kind, principal=principal, role=chosen.id)
        actor = await principal_of(db_session, owner)
        return await bindings.add_member(data, role=chosen, project=project, actor=actor)

    return call


async def test_a_provider_makes_an_address_enough(add, providers):
    binding = await add("person", "New@example.com")
    assert (binding.user.email, binding.user.password[0]) == ("new@example.com", "!")
    assert await add("person", "new@example.com") == binding


async def test_a_refused_role_leaves_no_account_behind(shop, owner, client_of, make, providers, db_session):
    body = {"kind": "person", "principal": "new@example.com", "role": str((await make.role("project-creator")).id)}
    refused = await (await client_of(owner)).post("/projects/shop/members/create", json=body)
    assert problem(refused) == (400, "instance_role")
    assert await db_session.scalar(select(m.User).where(m.User.email == "new@example.com")) is None


async def test_a_group_is_named_before_anybody_of_it_signs_in(add):
    binding = await add("group", "data-science")
    assert binding.group.name == "data-science"
    assert await add("group", str(binding.group_id)) == binding
    with pytest.raises(ApplicationError):
        await add("group", "x" * 151)


async def test_ids_have_to_exist_and_to_match(add, make):
    person = await make.user()
    assert (await add("person", str(person.id))).user == person
    with pytest.raises(NotFoundError):
        await add("service", str(person.id), project=await make.project())
    with pytest.raises(ApplicationError, match="is no id"):
        await add("person", "pat")


async def test_a_member_is_added_listed_and_removed(shop, owner, client_of, make):
    client, person = await client_of(owner), await make.user(first_name="Pat")
    role = str((await make.role("viewer")).id)
    added = await posted(client, "/projects/shop/members/create", kind="person", principal=person.email, role=role)
    assert (added["name"], added["role"], added["environments"]) == ("Pat", "viewer", "all")
    listed = await got(client, "/projects/shop/members")
    assert added in listed["bindings"]
    assert "trigger" not in {binding["role"] for binding in listed["bindings"]}
    delete = f"/projects/shop/members/{added['id']}/delete"
    assert await posted(client, delete) == {"deleted": True}
    assert problem(await client.post(delete)) == (404, "not_found")


async def test_a_lead_adds_members_with_the_roles_the_lead_holds(shop, client_of, make):
    client = await client_of(await make.member(shop, "admin", "dev"))
    body = {"kind": "person", "principal": (await make.user()).email, "role": str((await make.role("viewer")).id)}
    assert problem(await client.post("/projects/shop/members/create", json=body)) == (400, "grant_ceiling")
    await posted(client, "/projects/shop/members/create", **body, environments="dev")


async def test_the_instance_has_members_of_its_own(owner, client_of, make):
    client, person = await client_of(owner), await make.user()
    role = str((await make.role("project-creator")).id)
    added = await posted(client, "/instance/members/create", kind="person", principal=str(person.id), role=role)
    assert added in (await got(client, "/instance/members"))["bindings"]
    assert await posted(client, f"/instance/members/{added['id']}/delete") == {"deleted": True}
