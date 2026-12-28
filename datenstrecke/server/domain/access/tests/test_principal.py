import pytest
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import Principal, principal_of
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.accounts.services.tokens import TokenService
from datenstrecke.server.tests.database import queries_counted


async def projects_with(session, principal, scope, environment=""):
    return set(await session.scalars(select(m.Project.slug).where(principal.projects(scope, environment))))


async def test_everything_is_denied_by_default(db_session, make):
    project, user = await make.project(), await make.user()
    assert not (await principal_of(db_session, user)).holds(Scope.PROJECT_READ, project.slug)


async def test_a_binding_counts_only_in_its_environments(db_session, make):
    project = await make.project(slug="shop")
    principal = await principal_of(db_session, await make.member(project, "developer", "dev"))
    assert principal.holds(Scope.FLOW_RUN, "shop", "work")
    assert not principal.holds(Scope.FLOW_RUN, "shop", "prod")
    # These do not depend on the environment.
    assert principal.holds(Scope.FLOW_WRITE, "shop")
    assert principal.holds(Scope.FLOW_READ, "shop", "prod")


async def test_a_binding_counts_only_in_its_project(db_session, make):
    project = await make.project(slug="shop")
    principal = await principal_of(db_session, await make.member(project, "viewer"))
    assert not principal.holds(Scope.PROJECT_READ, "other")
    assert not principal.holds(Scope.PROJECT_CREATE)


async def test_groups_bring_their_bindings(db_session, make):
    project, user = await make.project(slug="shop"), await make.user()
    group = await make.group("ml")
    await make.binding(None, project, "operator", "prod", group=group)
    assert not (await principal_of(db_session, user)).holds(Scope.RUN_APPROVE, "shop", "prod")
    await db_session.execute(m.membership.insert().values(user_id=user.id, group_id=group.id))
    assert (await principal_of(db_session, user)).holds(Scope.RUN_APPROVE, "shop", "prod")


@pytest.fixture
async def people(db_session, make):
    """Everything that a permission can depend on: the role, its place, its environments, groups and the account."""
    first, second, _ = [await make.project() for _ in range(3)]
    direct, member, everywhere = await make.user(), await make.user(), await make.user()
    gone = await make.user(is_active=False)
    await make.binding(direct, first, "viewer", "dev")
    await make.binding(direct, second, "trigger")
    await make.binding(None, second, "operator", "prod", group=await make.group("team", member))
    await make.binding(everywhere, None, "instance-admin")
    await make.binding(gone, None, "instance-admin")
    return [await principal_of(db_session, user) for user in (direct, member, everywhere, gone, await make.user())]


async def test_the_list_of_projects_agrees_with_the_check_of_one(db_session, people):
    slugs = set(await db_session.scalars(select(m.Project.slug)))
    for principal in people:
        for scope in Scope:
            for environment in ("", "prod", "work"):
                one_by_one = {slug for slug in slugs if principal.holds(scope, slug, environment)}
                assert await projects_with(db_session, principal, scope, environment) == one_by_one


async def test_a_token_needs_the_scope_as_well(db_session, make, owner):
    project, _ = await make.project(), await make.project()
    token, _ = await TokenService(db_session).issue(
        owner=owner, project=project, name="ci", scopes=["run:read"], days=5
    )
    principal = Principal(owner, (await principal_of(db_session, owner)).grants, token)
    assert await projects_with(db_session, principal, Scope.RUN_READ, "prod") == {project.slug}
    assert not await projects_with(db_session, principal, Scope.PROJECT_READ)


async def test_one_query_reads_a_principal(db_session, make):
    user = await make.user()
    for _ in range(3):
        await make.binding(user, await make.project())
    with queries_counted() as queries:
        principal = await principal_of(db_session, user)
        assert len(principal.grants) == 3
        assert "flow:read" in principal.scopes(principal.grants[0].project, "prod")
    assert len(queries) == 1
