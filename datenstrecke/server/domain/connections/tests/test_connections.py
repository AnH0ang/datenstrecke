import pytest
from sqlalchemy import select

from datenstrecke.server import config
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.connections.services import testing
from datenstrecke.server.domain.connections.services.connections import ConnectionService
from datenstrecke.server.domain.projects.services.branches import BranchService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem

S3 = {"type": "s3", "bucket": "lake", "region": "eu-central-1", "access_key_id": "AK", "secret_access_key": "hush"}


@pytest.fixture
def define(db_session, shop):
    async def call(name="lake", **bindings):
        found = await ConnectionService(db_session).define(shop, name=name, description="", bindings=bindings)
        await db_session.commit()
        return found

    return call


async def test_secrets_are_never_read_back(define, owner, client_of):
    await define(prod=S3)
    text = (await (await client_of(owner)).get("/projects/shop/connections")).text
    assert "hush" not in text
    assert '"secrets":["secret_access_key"]' in text


async def test_payloads_hold_no_secrets(db_session, shop, define):
    await define(prod=S3)
    bindings, secrets = await ConnectionService(db_session).resolve(shop, "prod")
    assert "hush" not in str(bindings)
    assert secrets == {"DATENSTRECKE_SECRET_LAKE_SECRET_ACCESS_KEY": "hush"}
    # A branch has no binding of prod.
    bindings, secrets = await ConnectionService(db_session).resolve(shop, "work")
    assert ("lake" in bindings, secrets) == (False, {})


async def test_a_left_out_secret_keeps_its_value(db_session, define):
    await define(prod=S3)
    changed = {key: value for key, value in S3.items() if key != "secret_access_key"} | {"bucket": "lake2"}
    await define(prod=changed)
    binding = await db_session.scalar(select(m.Binding).where(m.Binding.type == "s3"))
    assert (binding.config["bucket"], binding.secrets) == ("lake2", {"secret_access_key": "hush"})


@pytest.mark.parametrize("root", ["../other", "a/../../x"])
async def test_local_folders_stay_in_the_project(define, root):
    with pytest.raises(ApplicationError, match="must stay inside"):
        await define("x", dev={"type": "local", "root": root})


async def test_an_absolute_folder_is_one_of_the_project(define):
    connection = await define("x", dev={"type": "local", "root": "/etc"})
    assert connection.bindings[0].config["root"].endswith("/data/shop/etc")


async def test_bad_connections_are_refused(define):
    for name, binding, message in (
        ("x", {"type": "ftp"}, "Unknown connection type"),
        ("x", {"type": "s3"}, "bucket"),
        ("project", None, "built in"),
        ("Lake", None, "Use lower-case letters"),
    ):
        with pytest.raises(ApplicationError, match=message):
            await define(name, dev=binding)


async def test_a_database_keeps_its_secrets_apart_and_numbers_come_as_text(define):
    given = {"type": "snowflake", "account": "acme-one", "database": "SHOP", "user": "etl", "private_key": "PEM"}
    server = {"type": "mysql", "host": "db", "port": "3307", "database": "shop", "user": "etl", "password": "hush"}
    connection = await define("crm", prod=given, dev=server)
    prod, dev = connection.bindings
    assert (prod.secrets, "private_key" in prod.config) == ({"private_key": "PEM"}, False)
    assert (dev.secrets, dev.config["port"]) == ({"password": "hush"}, "3307")
    with pytest.raises(ApplicationError, match="port"):
        await define("crm", dev={**server, "port": "x"})
    with pytest.raises(ApplicationError, match="encryption"):
        await define("crm", dev={**server, "encryption": "maybe"})


async def test_a_connection_is_set_listed_tested_and_deleted(shop, owner, client_of, inline):
    client, address = await client_of(owner), "/projects/shop/connections/more"
    (shop.data_folder / "more").mkdir()
    made = await posted(client, address, description="More", prod={"type": "local", "root": "more"})
    assert (made["name"], made["used_by"], [item["kind"] for item in made["bindings"]]) == ("more", [], ["prod"])
    listed = (await got(client, "/projects/shop/connections"))["connections"]
    assert {item["name"]: item["used_by"] for item in listed} == {"files": ["orders", "out"], "more": []}
    assert await posted(client, f"{address}/test", kind="prod") == {"ok": True, "error": "", "entries": 0}
    # A binding that is null goes, and one that is left out stays.
    assert (await posted(client, address))["bindings"][0]["tested_at"] is not None
    assert (await posted(client, address, prod=None))["bindings"] == []
    assert await posted(client, f"{address}/delete") == {"deleted": True}
    assert (await client.post(f"{address}/test", json={"kind": "prod"})).status_code == 404


async def test_the_files_of_a_connection_can_be_browsed(shop, owner, client_of, inline):
    client, address = await client_of(owner), "/projects/shop/connections/files/browse"
    found = (await got(client, address, env="work"))["entries"]
    assert [entry["name"] for entry in found] == ["orders.parquet"]
    assert problem(await client.get(f"{address}?env=nope")) == (400, "unknown_ref")


async def outcome_of(session, project, kind):
    """The result of a test, and what the bindings remember of it."""
    connection = await ConnectionService(session).find(project, "files")
    result = await testing.connection_test(session, project, connection, kind)
    await session.commit()
    async with config.alchemy.open(direct=True) as other:
        bindings = (await ConnectionService(other).find(project, "files")).bindings
    return result, {binding.kind: binding for binding in bindings}


def fail_with(code):
    async def task_run(*args, **values):
        raise ApplicationError("It does not work", code=code)

    return task_run


async def test_a_listing_is_counted_and_remembered(db_session, shop, inline):
    result, bindings = await outcome_of(db_session, shop, "prod")
    assert (result.ok, result.error, result.entries) == (True, "", 1)
    assert (bindings["prod"].tested_at is None, bindings["dev"].tested_at is None) == (False, True)


async def test_an_error_of_the_connection_is_remembered(db_session, shop, monkeypatch):
    monkeypatch.setattr(testing, "task_run", fail_with("project_error"))
    result, bindings = await outcome_of(db_session, shop, "prod")
    assert (result.ok, result.error, bindings["prod"].test_error) == (False, "It does not work", "It does not work")


@pytest.mark.parametrize("code", ["pool_offline", "temporal_offline"])
async def test_an_offline_worker_says_nothing_about_the_connection(db_session, shop, monkeypatch, code):
    monkeypatch.setattr(testing, "task_run", fail_with(code))
    with pytest.raises(ApplicationError):
        await outcome_of(db_session, shop, "prod")


async def test_dev_bindings_need_a_branch(db_session, shop):
    await BranchService(db_session).remove(shop, "work")
    with pytest.raises(ApplicationError, match="Create a branch first"):
        await outcome_of(db_session, shop, "dev")
