import json

import pytest

from datenstrecke.server.domain.access.audit import entry_make
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.services.audit import entries_find
from datenstrecke.server.tests.client import got


@pytest.fixture
async def entries(db_session, owner):
    actor = Principal(owner, [])
    db_session.add_all(
        [entry_make(actor, "run_create", project="shop", target="abc"), entry_make(actor, "role_create")]
    )
    await db_session.commit()


async def operations(session, **values):
    return {row.operation for row in await session.execute(entries_find(**values))}


async def test_a_project_sees_only_its_own_entries(db_session, entries):
    assert await operations(db_session, project="shop") == {"run_create"}
    assert await operations(db_session) == {"run_create", "role_create"}


@pytest.mark.parametrize(
    ("search", "expected"),
    [
        ("RUN_", {"run_create"}),
        ("abc", {"run_create"}),
        ("owner@", {"run_create", "role_create"}),
        ("nothing", set()),
        ("%", set()),
        ("", {"run_create", "role_create"}),
    ],
)
async def test_the_search_looks_at_who_did_what_to_what(db_session, entries, search, expected):
    assert await operations(db_session, search=search) == expected


async def test_what_a_request_names_is_cut_to_what_fits(db_session, owner):
    entry = entry_make(
        Principal(owner, []), "x", project="p" * 80, environment="e" * 200, target="t" * 400, request_id="r" * 80
    )
    db_session.add(entry)
    await db_session.commit()
    lengths = [len(value) for value in (entry.project, entry.environment, entry.target, entry.request_id)]
    assert lengths == [64, 128, 300, 64]


async def test_a_list_goes_on_where_the_last_page_ended(db_session, owner, client_of):
    for number in range(5):
        db_session.add(entry_make(Principal(owner, []), f"operation{number}"))
        await db_session.flush()
    client, address, seen, pages = await client_of(owner), "/instance/audit?search=operation&limit=2", [], []
    while address:
        page = await got(client, address)
        pages.append(page)
        seen.append([entry["operation"] for entry in page["results"]])
        address = page["next"]
    assert seen == [["operation4", "operation3"], ["operation2", "operation1"], ["operation0"]]
    assert pages[0]["previous"] is None
    # And back again.
    before = await got(client, pages[2]["previous"])
    assert before["results"] == pages[1]["results"]
    assert (await got(client, before["previous"]))["results"] == pages[0]["results"]
    assert (await client.get("/instance/audit?cursor=nonsense")).status_code == 400
    assert (await client.get("/instance/audit?limit=201")).status_code == 400


async def test_the_log_is_exported_line_by_line(entries, owner, client_of, make):
    await make.project(slug="shop")
    client = await client_of(owner)
    exported = await client.get("/projects/shop/audit/export")
    assert exported.headers["Content-Disposition"] == 'attachment; filename="shop-audit.jsonl"'
    assert json.loads(exported.text.splitlines()[0])["operation"] == "run_create"
    assert (await got(client, "/projects/shop/audit"))["results"][0]["operation"] == "audit_export"
