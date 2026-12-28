import pytest
from click.testing import CliRunner
from sqlalchemy import func, select
from sqlalchemy.orm import undefer

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.principal import principal_of
from datenstrecke.server.domain.accounts.services.setup import administrator_setup
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.crypt import password_verify
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem

PASSWORD = "correct-horse-battery"
DJANGO = "pbkdf2_sha256$1000$salt$a/9P/DQ4yc9l+iRp5+MlZGBJZJ0KShzVT3wnUmnT2VU="
"""`correct-horse-battery`, as Django stored it."""


@pytest.fixture
async def pat(db_session):
    user = await UserService(db_session).add_person(email="pat@example.com", password=PASSWORD)
    await db_session.commit()
    return user


async def sign_in(client, **values):
    return await client.post("/session/create", json={"email": "Pat@example.com", "password": PASSWORD, **values})


async def sign_up(client, **values):
    body = {"name": "Pat Doe", "email": "pat@example.com", "password": PASSWORD, **values}
    return await client.post("/account/create", json=body)


async def test_a_person_signs_in_and_out(pat, browser, db_session):
    client = browser()
    assert (await sign_in(client)).json()["user"]["id"] == str(pat.id)
    assert (await got(client, "/session"))["user"]["email"] == "pat@example.com"
    signed_in = select(func.count()).select_from(m.AuditEntry).where(m.AuditEntry.operation == "sign_in")
    assert await db_session.scalar(signed_in) == 1
    await posted(client, "/session/delete")
    assert (await got(client, "/session"))["user"] is None


async def test_a_session_ends_on_the_server_too(pat, browser):
    client = browser()
    await sign_in(client)
    stolen = client.cookies["sessionid"]
    await posted(client, "/session/delete")
    client.cookies.set("sessionid", stolen)
    assert (await got(client, "/session"))["user"] is None


async def test_a_forged_request_is_refused(pat, browser):
    client = browser()
    await sign_in(client)
    del client.headers["X-CSRFToken"]
    assert problem(await client.post("/session/delete")) == (403, "permission_denied")


async def test_wrong_passwords_and_closed_doors(pat, browser, settings):
    assert problem(await sign_in(browser(), password="wrong")) == (400, "wrong_credentials")
    assert problem(await sign_in(browser(), email="nobody@example.com")) == (400, "wrong_credentials")
    settings.server.password_sign_in = False
    assert problem(await sign_in(browser())) == (400, "password_disabled")


async def test_a_password_from_before_opens_the_account_and_is_stored_anew(pat, browser, db_session):
    pat.password = DJANGO
    await db_session.commit()
    assert (await sign_in(browser())).status_code == 200
    await db_session.refresh(pat, ["password"])
    assert pat.password.startswith("$argon2id$")
    assert (await sign_in(browser())).status_code == 200


async def test_who_is_switched_off_is_signed_out(pat, browser, db_session):
    client = browser()
    await sign_in(client)
    await UserService(db_session).activate(pat, False)
    await db_session.commit()
    assert (await got(client, "/session"))["user"] is None
    assert problem(await sign_in(browser())) == (400, "wrong_credentials")


async def test_a_service_account_has_no_session(db_session, make, browser):
    account = await UserService(db_session).add_service_account(await make.project(), "ci")
    account.username = "ci@example.com"
    await UserService(db_session).password_set(account, PASSWORD)
    await db_session.commit()
    assert problem(await sign_in(browser(), email="ci@example.com")) == (400, "wrong_credentials")


async def test_the_providers_are_the_buttons_of_the_sign_in_page(browser, providers):
    assert (await got(browser(), "/session"))["providers"] == [
        {"id": "oidc", "name": "Single sign-on", "url": "/accounts/oidc/oidc/login/"},
        {"id": "google", "name": "Google", "url": "/accounts/oidc/google/login/"},
        {"id": "gitlab", "name": "GitLab", "url": "/accounts/oidc/gitlab/login/"},
        {"id": "github", "name": "GitHub", "url": "/accounts/github/login/"},
    ]


async def test_a_new_account_sees_no_project_before_it_has_a_role(shop, browser, make, db_session):
    client = browser()
    assert (await sign_up(client)).json()["user"]["name"] == "Pat Doe"
    assert (await got(client, "/projects"))["projects"] == []
    await make.binding(await UserService(db_session).get_one(email="pat@example.com"), shop)
    assert [project["slug"] for project in (await got(client, "/projects"))["projects"]] == ["shop"]


async def test_sign_up_needs_passwords(browser, settings):
    assert (await got(browser(), "/session"))["sign_up"]
    settings.server.password_sign_in = False
    assert not (await got(browser(), "/session"))["sign_up"]
    assert problem(await sign_up(browser())) == (400, "sign_up_closed")


async def test_a_provider_closes_the_sign_up(browser, providers, db_session):
    assert not (await got(browser(), "/session"))["sign_up"]
    assert problem(await sign_up(browser())) == (400, "sign_up_closed")
    with pytest.raises(ApplicationError, match="identity provider"):
        await UserService(db_session).sign_up(name="Pat", email="pat@example.com", password=PASSWORD)


async def test_sign_up_never_opens_an_account_that_exists(browser, db_session):
    added = await UserService(db_session).add_person(email="pat@example.com")
    await db_session.commit()
    assert problem(await sign_up(browser(), email="PAT@example.com")) == (400, "unique")
    await db_session.refresh(added, ["password"])
    assert added.password.startswith("!")


@pytest.mark.parametrize(("password", "code"), [("password", "password_too_common"), ("x1!", "password_too_short")])
async def test_weak_passwords_are_refused(browser, password, code):
    refused = await sign_up(browser(), password=password)
    assert (*problem(refused), refused.json()["errors"][0]["attr"]) == (400, code, "password")


async def test_the_address_of_the_administrator_gives_no_role_away(browser, db_session):
    early = browser()
    await sign_up(early, email="boss@example.com")
    assert (await got(early, "/session"))["instance_scopes"] == []
    boss = await administrator_setup(db_session, email="Boss@example.com", password="of-the-operator")
    await db_session.commit()
    assert "instance:admin" in (await principal_of(db_session, boss)).scopes("", "")
    assert password_verify("of-the-operator", boss.password)
    assert (await got(early, "/session"))["user"] is None


async def test_the_administrator_is_made_once(db_session):
    made = await administrator_setup(db_session, email="Boss@example.com", password="of-the-operator")
    before = made.password
    again = await administrator_setup(db_session, email="boss@example.com", password="of-the-operator")
    assert (again, again.password) == (made, before)


async def test_attempts_are_limited(browser):
    client = browser()
    assert {(await sign_up(client, password="no")).status_code for _ in range(100)} == {400}
    assert problem(await sign_up(client)) == (429, "throttled")


async def test_a_member_needs_an_account_first(shop, owner, client_of, make):
    body = {"kind": "person", "principal": "new@example.com", "role": str((await make.role("viewer")).id)}
    refused = await (await client_of(owner)).post("/projects/shop/members/create", json=body)
    assert problem(refused) == (400, "unknown_person")


async def test_an_operator_manages_accounts_from_the_command_line(database, db_session):
    from anyio.to_thread import run_sync

    from datenstrecke.server import config
    from datenstrecke.server.cli import users

    async def run(*args):
        # A command has an event loop of its own, and so it needs connections of its own.
        await config.alchemy.engine.dispose()
        result = await run_sync(CliRunner().invoke, users, args)
        config.alchemy.__dict__.pop("engine", None)
        config.alchemy.__dict__.pop("direct", None)
        config.alchemy.engine_instance = None
        return result

    await db_session.close()
    made = await run("create-admin", "--email", "root@example.com", "--password", "of-the-operator")
    assert (made.exit_code, made.output) == (0, "root@example.com is an administrator\n")
    assert (await run("deactivate", "root@example.com")).exit_code == 0
    assert "There is no account" in (await run("activate", "nobody@example.com")).output
    async with config.alchemy.open() as session:
        found = select(m.User).where(m.User.username == "root@example.com").options(undefer(m.User.password))
        assert not (await session.scalar(found)).is_active
