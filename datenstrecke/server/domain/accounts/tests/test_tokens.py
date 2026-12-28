from datetime import timedelta

import pytest

from datenstrecke.server.db.base import now
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.accounts.services.tokens import TokenService
from datenstrecke.server.domain.accounts.services.users import UserService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import client_make, got, posted, problem
from datenstrecke.server.tests.database import queries_counted


@pytest.fixture
def tokens(db_session):
    return TokenService(db_session)


@pytest.fixture
async def ci(tokens, make, owner):
    """A token of the owner, and its secret."""
    project = await make.project(slug="shop")
    token, secret = await tokens.issue(owner=owner, project=project, name="ci", scopes=["run:read", "flow:*"], days=5)
    await make.session.commit()
    return token, secret


async def test_a_token_narrows_its_owner(tokens, ci):
    token, secret = ci
    assert secret.startswith("dst_")
    assert secret not in token.digest
    principal = await tokens.use(secret)
    assert principal.token.id == token.id
    assert principal.holds(Scope.FLOW_RUN, "shop", "prod")
    assert not principal.holds(Scope.MODEL_PROMOTE, "shop", "prod")
    assert not principal.holds(Scope.FLOW_READ, "other")


async def test_a_token_cannot_hold_more_than_its_owner(tokens, make):
    project = await make.project()
    viewer = await make.member(project, "viewer")
    with pytest.raises(ApplicationError, match="does not hold flow:write"):
        await tokens.issue(owner=viewer, project=project, name="x", scopes=["flow:write"], days=5)


async def test_an_expired_token_is_nobody(tokens, ci):
    token, secret = ci
    token.expires_at = now() - timedelta(seconds=1)
    await tokens.save(token)
    assert await tokens.use(secret) is None
    assert await tokens.use("dst_unknown") is None


async def test_the_last_use_is_kept_to_the_minute(tokens, ci):
    _, secret = ci
    first = (await tokens.use(secret)).token.last_used_at
    assert first is not None
    with queries_counted() as queries:
        assert (await tokens.use(secret)).token.last_used_at == first
    assert len(queries) == 1


async def test_a_token_ends_with_its_owner(tokens, ci, owner):
    owner.is_active = False
    await tokens.save(owner)
    assert await tokens.use(ci[1]) is None


async def test_tokens_come_with_their_owner_and_project(db_session, tokens, make, owner):
    project = await make.project()
    for name in ("one", "two", "three"):
        await tokens.issue(owner=owner, project=project, name=name, scopes=["run:read"], days=5)
    with queries_counted() as queries:
        found = [(token.name, token.user.label, token.project.slug) for token in await tokens.of_user(owner)]
    assert found == [(name, "Olga", project.slug) for name in ("three", "two", "one")]
    assert len(queries) == 1
    account = await UserService(db_session).add_service_account(project, "ci")
    assert await tokens.of_service_accounts(project) == []
    assert await tokens.of_user(account) == []


async def test_a_service_account_gets_a_token_and_loses_it(shop, owner, client_of, make, app, db_session):
    client = await client_of(owner)
    account = await posted(client, "/projects/shop/service-accounts/create", name="ci")
    await make.binding(await UserService(db_session).get_one(username="shop+ci"), shop)
    address = f"/projects/shop/service-accounts/{account['id']}/tokens"
    made = await posted(client, address, name="github", scopes=["project:read"])

    async with client_make(app, Authorization=f"Bearer {made['secret']}") as ci:
        assert (await got(ci, "/projects/shop"))["slug"] == "shop"
        assert [project["slug"] for project in (await got(ci, "/projects"))["projects"]] == ["shop"]
        listed = await got(client, "/projects/shop/service-accounts")
        assert [token["name"] for token in listed["tokens"]] == ["github"]
        assert {item["name"]: item["built_in"] for item in listed["accounts"]} == {"ci": False, "trigger": True}
        assert await posted(client, f"/projects/shop/tokens/{made['token']['id']}/revoke") == {"revoked": True}
        assert problem(await ci.get("/projects/shop")) == (401, "authentication_failed")


async def test_the_api_keeps_the_account_of_the_triggers(shop, owner, client_of, db_session):
    account = await UserService(db_session).get_one(username="shop+trigger")
    refused = await (await client_of(owner)).post(f"/projects/shop/service-accounts/{account.id}/delete")
    assert problem(refused) == (400, "built_in_account")


async def test_a_token_makes_no_tokens(shop, owner, client_of, app):
    client, body = await client_of(owner), {"name": "x", "scopes": ["project:read"], "project": "shop"}
    made = await posted(client, "/tokens/create", **body)
    async with client_make(app, Authorization=f"Bearer {made['secret']}") as program:
        assert problem(await program.post("/tokens/create", json=body)) == (400, "needs_session")
    assert await posted(client, f"/tokens/{made['token']['id']}/revoke") == {"revoked": True}
    assert (await got(client, "/tokens")) == {"tokens": []}


async def test_a_program_needs_no_token_against_forged_requests(ci, app):
    async with client_make(app, Authorization=f"Bearer {ci[1]}") as program:
        program.cookies.clear()
        del program.headers["X-CSRFToken"]
        assert problem(await program.post("/projects/shop/sync")) == (403, "permission_denied")
        assert (await program.post("/projects/shop/check?env=work", json={})).json()["errors"][0]["detail"] == (
            "Missing scope dataset:read"
        )
