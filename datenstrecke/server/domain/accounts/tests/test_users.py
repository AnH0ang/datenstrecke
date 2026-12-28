import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.accounts.services.groups import GroupService
from datenstrecke.server.domain.accounts.services.tokens import TokenService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.exceptions import ApplicationError


@pytest.fixture
def users(db_session):
    return UserService(db_session)


async def test_an_address_is_enough(users):
    user = await users.add_person(email="Pat@Example.com")
    assert (user.username, user.email, user.password[0]) == ("pat@example.com", "pat@example.com", "!")


async def test_a_name_is_split(users):
    user = await users.add_person(email="pat@example.com", name="Pat van Doe", password="correct-horse")
    assert (user.first_name, user.last_name, user.label) == ("Pat", "van Doe", "Pat van Doe")


@pytest.mark.parametrize("email", ["pat", "pat@", "pat doe@example.com", f"{'p' * 150}@example.com"])
async def test_bad_addresses_are_refused(users, email):
    with pytest.raises(ApplicationError, match="is no e-mail address"):
        await users.add_person(email=email)


async def test_an_address_has_one_account(users):
    await users.add_person(email="pat@example.com")
    with pytest.raises(ApplicationError, match=r"There is an account for pat@example\.com already"):
        await users.add_person(email="PAT@example.com")


async def test_only_people_who_can_sign_in_are_listed(users, make):
    second, first = await make.user(email="b@example.com"), await make.user(email="a@example.com")
    await make.user(is_active=False)
    await users.add_service_account(await make.project(), "ci")
    assert await users.people() == [first, second]


async def test_the_database_names_people_as_the_server_does(db_session, users, make):
    await users.add_service_account(await make.project(), "ci")
    for values in ({"first_name": "Pat", "last_name": "Doe"}, {"first_name": ""}, {"first_name": "", "email": ""}):
        await make.user(username=f"user{len(values)}{values.get('last_name', '')}", **values)
    for user, label in await db_session.execute(select(m.User, m.User.label)):
        assert user.label == label


async def test_groups_are_those_of_the_provider(db_session, make):
    user, groups = await make.user(), GroupService(db_session)
    await make.group("left", user)
    await make.group("stays", user)
    await groups.sync(user, ["stays", "new"])
    assert await groups.names_of(user) == ["new", "stays"]
    assert await groups.exists(name="left")


async def test_a_service_account_loses_everything_but_its_row(db_session, users, make):
    project = await make.project()
    account = await users.add_service_account(project, "Nightly CI")
    assert account.username == f"{project.slug}+nightly-ci"
    await make.binding(account, project)
    tokens = TokenService(db_session)
    _, secret = await tokens.issue(owner=account, project=project, name="ci", scopes=["run:read"], days=5)
    await users.remove_service_account(account)
    bindings = select(func.count()).select_from(m.RoleBinding).where(m.RoleBinding.user_id == account.id)
    assert (account.is_active, await db_session.scalar(bindings)) == (False, 0)
    assert await tokens.use(secret) is None
    assert await users.service_accounts(project) == []


async def test_the_account_of_the_triggers_stays(users, make):
    account = await users.add_service_account(await make.project(), "trigger")
    with pytest.raises(ApplicationError, match="Triggers need this account"):
        await users.remove_service_account(account)
    assert account.is_active
