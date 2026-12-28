from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.audit import scope_of
from datenstrecke.server.tests.client import got, problem, reason

WITHOUT_A_SCOPE = {
    "account_create", "session_get", "session_create", "session_delete", "token_list", "token_create", "token_revoke",
    "role_list", "scope_list", "project_list", "inbox_list", "pool_list", "gate_notebook", "flow_schema_get",
    "manifest_schema_get", "connection_schema_get", "check_schema_get",
}  # fmt: skip


async def newest_entry(session):
    return await session.scalar(select(m.AuditEntry).order_by(m.AuditEntry.id.desc()).limit(1))


async def test_a_refusal_names_the_scope_and_is_audited(shop, client_of, make, db_session):
    client = await client_of(await make.member(shop, "viewer"))
    response = await client.post("/projects/shop/build?env=prod", json={"targets": []})
    assert reason(response) == (403, "Missing scope flow:run")
    entry = await newest_entry(db_session)
    assert (entry.operation, entry.outcome, entry.environment) == ("run_create", "denied", "prod")
    assert (entry.scope, entry.project) == ("flow:run", "shop")


async def test_nobody_is_signed_in(browser):
    assert problem(await browser().get("/projects")) == (401, "not_authenticated")
    assert problem(await browser().post("/projects/shop/build?env=prod", json={})) == (401, "not_authenticated")


async def test_effective_scopes_list_the_environments(shop, client_of, make):
    analyst = await make.member(shop, "analyst", "dev")
    client = await client_of(analyst)
    found = await got(client, "/projects/shop/scopes")
    assert "flow:run" in found["dev"]
    assert "flow:run" not in found["prod"]
    assert "flow:write" in found["prod"]
    assert await got(client, f"/projects/shop/principals/{analyst.id}/scopes") == found


def test_every_operation_declares_who_may_call_it(app):
    """An endpoint without a scope must be in this list, on purpose."""
    handlers = {
        handler.handler_name: handler
        for route in app.routes
        for handler in getattr(route, "route_handlers", [])
        if route.path.startswith("/api/v1/") and handler.resolve_include_in_schema()
    }
    assert len(handlers) == 123
    scoped = {name for name, handler in handlers.items() if scope_of(handler)}
    assert handlers.keys() - scoped == WITHOUT_A_SCOPE


async def test_a_long_name_does_not_break_the_request(owner, client_of, db_session):
    response = await (await client_of(owner)).post(f"/projects/{'a' * 65}/sync")
    assert response.status_code == 404
    entry = await newest_entry(db_session)
    assert (entry.operation, entry.outcome, entry.project) == ("project_sync", "failed", "a" * 64)


async def test_the_gates_open_for_who_has_the_scope(shop, owner, client_of, make):
    viewer = await client_of(await make.member(shop, "viewer"))
    for gate in ("mlflow", "temporal"):
        assert await got(await client_of(owner), f"/gates/{gate}") == {"allowed": True}
        assert (await viewer.get(f"/gates/{gate}")).status_code == 403
