from datetime import UTC, datetime, timedelta

import polars as pl
import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.engine.schemas import schema_of
from datenstrecke.server.domain.flows import tasks
from datenstrecke.server.domain.flows.queries import code_get, graph_get, lineage_get, overrides_check
from datenstrecke.server.domain.flows.tasks import task_execute, task_run
from datenstrecke.server.domain.projects.definitions import definition_at
from datenstrecke.server.domain.projects.schemas import FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create
from datenstrecke.server.integrations import engines, temporal
from datenstrecke.server.integrations.runtime import InfrastructureError
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem, reason
from datenstrecke.server.tests.work import CODE, PATH, build, edit, save

CHECK, PREVIEW, PLAN, PROFILE = (f"/projects/shop/{name}?env=work" for name in ("check", "preview", "plan", "profile"))


async def test_the_graph_shows_datasets_and_transforms(shop, owner, client_of):
    graph = await got(await client_of(owner), "/projects/shop/graph?ref=work")
    assert {node["node"]: (node["role"], node["needs"]) for node in graph["nodes"]} == {
        "orders": ("dataset", []),
        "totals": ("dataset", ["sum_up"]),
        "out": ("dataset", ["export"]),
        "sum_up": ("transform", ["orders"]),
        "export": ("transform", ["totals"]),
    }
    assert graph["diagnostics"] == graph_get("shop", "work")["diagnostics"] == []


async def test_lineage_goes_both_ways(shop):
    assert lineage_get(definition_at("shop", "work"), "totals") == (["orders"], ["out"])


async def test_a_transform_reads_as_code(shop, owner, client_of):
    assert "SUM(amount)" in code_get("shop", "work", "sum_up", {})
    assert "MAX(amount)" in code_get("shop", "work", "sum_up", {PATH: FLOW.replace("SUM(amount)", "MAX(amount)")})
    with pytest.raises(ApplicationError, match="has errors"):
        code_get("shop", "work", "nope", {})
    answer = await posted(await client_of(owner), "/projects/shop/code?env=work", node="sum_up")
    assert "group_by" in answer["code"]


@pytest.mark.parametrize("path", ["steps/x.py", "pyproject.toml", "flows/x.py"])
async def test_unsaved_text_never_replaces_code(shop, path):
    with pytest.raises(ApplicationError, match="Only flows and the manifest"):
        overrides_check({path: ""})
    with pytest.raises(ApplicationError, match="Only flows and the manifest"):
        code_get("shop", "work", "sum_up", {path: ""})


async def test_the_schemas_are_public(browser):
    for name in ("flow", "manifest", "connection", "check"):
        response = await browser().get(f"/schema/{name}.json")
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "public, max-age=300"
        assert response.json()["title"] == schema_of(name)["title"]


async def test_the_functions_of_a_project_are_listed(shop, owner, client_of):
    head = "def clean(orders: pl.LazyFrame, *, least: float = 0) -> pl.LazyFrame:"
    step = f'import polars as pl\n\n\n{head}\n    """Tidy."""\n'
    await save(shop, owner, step, path="steps/clean.py", base=None)
    [found] = (await got(await client_of(owner), "/projects/shop/steps?ref=work"))["steps"]
    assert (found["function"], found["description"], found["ports"]) == (
        "steps.clean:clean",
        "Tidy.",
        {"data": "table"},
    )
    assert found["params"] == [{"name": "least", "type": "float", "required": False, "default": 0}]


async def test_a_plan_says_how_long_steps_usually_take(shop, owner, inline, client_of, make):
    now = datetime.now(UTC)
    run = await make.run(shop)
    await make.step(run, node="sum_up", status="built", started_at=now - timedelta(seconds=30), finished_at=now)
    plan = await posted(await client_of(owner), PLAN)
    steps = {step["node"]: (step["action"], step["usual_duration"]) for step in plan["steps"]}
    assert steps == {"orders": ("inline", None), "sum_up": ("build", 30.0), "export": ("build", None)}


async def test_a_plan_takes_a_day_and_targets(shop, owner, inline, client_of):
    address = "/projects/shop/plan?env=prod&ref=work"
    plan = await posted(await client_of(owner), address, targets=["totals"], run_date="2026-01-31")
    assert (plan["run_date"], plan["environment"]) == ("2026-01-31", "prod")
    assert [step["node"] for step in plan["steps"]] == ["orders", "sum_up"]


async def test_unsaved_edits_can_be_checked_and_previewed(shop, owner, inline, client_of):
    client = await client_of(owner)
    checked = await posted(client, CHECK, overrides={PATH: FLOW.replace("SUM(amount)", "SUM(amuont)")})
    [first, *_] = checked["diagnostics"]
    assert first["message"] == "Column amuont not found. Did you mean amount?"
    assert (first["node"], first["line"]) == ("sum_up", 22)
    assert checked["schemas"]["orders"] == {"id": "Int64", "kind": "String", "amount": "Float64"}
    overrides = {PATH: FLOW.replace("SUM(amount)", "MAX(amount)")}
    response = await client.post(PREVIEW, json={"node": "sum_up", "ops": 1, "overrides": overrides})
    assert sorted(pl.read_ipc_stream(response.content)["amount"]) == [2.0, 3.0]
    body = {"node": "sum_up", "ops": 0, "column": "kind", "overrides": overrides}
    response = await client.post(PREVIEW, json=body)
    assert pl.read_ipc_stream(response.content).columns == ["value", "count"]
    refused = await client.post(PREVIEW, json={"node": "totals", "overrides": {"steps/x.py": "import os"}})
    assert problem(refused) == (400, "invalid_path")


async def test_unsaved_code_runs_only_for_who_may_write_code(shop, owner, inline, client_of, make):
    developer = await client_of(await make.member(shop, "developer", "dev"))
    analyst = await client_of(await make.member(shop, "analyst", "dev"))
    body = {"node": "double", "overrides": {PATH: FLOW + CODE}}
    for address in (PREVIEW, CHECK, PROFILE):
        assert reason(await analyst.post(address, json=body)) == (403, "Missing scope code:write")
    response = await developer.post(PREVIEW, json=body)
    assert sorted(pl.read_ipc_stream(response.content)["amount"]) == [2.0, 4.0, 6.0]
    assert (await posted(developer, CHECK, overrides=body["overrides"]))["diagnostics"] == []
    # Once it is saved, anybody who sees rows may run it.
    await save(shop, owner, FLOW + CODE)
    body["overrides"][PATH] = (FLOW + CODE).replace("SUM(amount)", "MAX(amount)")
    assert (await analyst.post(PREVIEW, json=body)).status_code == 200


async def test_the_state_of_the_graph_has_reasons(shop, owner, inline, client_of, db_session):
    await build(db_session, shop, owner, inline)
    await edit(shop, owner, "SUM(amount)", "MAX(amount)")
    steps = (await posted(await client_of(owner), CHECK))["steps"]
    assert (steps["sum_up"]["reason"], steps["sum_up"]["outputs"]) == ("definition changed", ["totals"])
    assert steps["export"]["reason"] == "upstream rebuilt: totals"


async def test_flow_tests_run_on_the_server(shop, owner, inline, client_of):
    case = "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n"
    files = [
        FileWrite("tests/main.yaml", case),
        FileWrite("tests/in.csv", "id,kind,amount\n1,a,1.0\n2,a,2.0\n"),
        FileWrite("tests/out.csv", "kind,amount\na,4.0\n"),
    ]
    await commit_create(shop, branch="work", message="Test", files=files, actor=owner)
    found = (await posted(await client_of(owner), "/projects/shop/tests?env=work"))["tests"]
    assert [(item["name"], item["transform"], item["passed"]) for item in found] == [("sums", "sum_up", False)]


async def test_the_columns_of_a_sample_come_with_steps_that_fit(shop, owner, inline, client_of, make):
    body = {"node": "sum_up", "ops": 0, "sample": {"kind": "filter", "by": "kind = 'a'"}}
    client = await client_of(owner)
    found = await posted(client, PROFILE, **body)
    kind = next(column for column in found["columns"] if column["name"] == "kind")
    assert (found["rows"], kind["histogram"]) == (2, [{"label": "a", "count": 2}])
    assert [(item["title"], item["op"]) for item in kind["suggestions"]] == [("Drop the column", {"drop": ["kind"]})]
    viewer = await client_of(await make.member(shop, "viewer"))
    assert (await viewer.post(PROFILE, json=body)).status_code == 403
    response = await client.post(PREVIEW, json=body)
    assert pl.read_ipc_stream(response.content)["id"].to_list() == [1, 3]


async def test_an_empty_pool_is_said_at_once(shop, db_session, monkeypatch):
    async def nobody(pool):
        return []

    monkeypatch.setattr(temporal, "pool_workers", nobody)
    monkeypatch.setattr(tasks, "SEEN", {})
    with pytest.raises(ApplicationError) as caught:
        await task_run(db_session, shop, "work", "inspect")
    assert caught.value.code == "pool_offline"


async def test_a_pool_that_answered_is_not_asked_again_at_once(monkeypatch):
    asked = []

    async def pool_workers(pool):
        asked.append(pool)
        return [{}]

    monkeypatch.setattr(temporal, "pool_workers", pool_workers)
    monkeypatch.setattr(tasks, "SEEN", {})
    for _ in range(3):
        await tasks.pool_check("interactive")
    assert asked == ["interactive"]
    monkeypatch.setattr(tasks, "FRESH", 0)
    await tasks.pool_check("interactive")
    assert len(asked) == 2


async def test_an_error_of_the_worker_reaches_the_caller(shop, db_session, inline):
    with pytest.raises(ApplicationError, match="nope"):
        await task_run(db_session, shop, "work", "plan", targets=["nope"])


async def test_a_worker_answers_also_when_the_project_is_gone(db_session):
    request = {"project": "gone", "environment": "work", "commit": "x", "task": "plan"}
    assert await task_execute(db_session, request) == {"value": None, "error": "Not found.", "code": "not_found"}


async def test_a_broken_worker_is_no_error_of_the_project(shop, db_session, inline, monkeypatch):
    async def killed(*args, **values):
        raise InfrastructureError("The process was killed")

    monkeypatch.setattr(engines, "engine_start", killed)
    with pytest.raises(ApplicationError) as caught:
        await task_run(db_session, shop, "work", "plan")
    assert (caught.value.code, caught.value.message) == ("infrastructure", "The process was killed")


async def test_nobody_holds_the_database_while_a_worker_works(shop, db_session, inline, monkeypatch):
    """A check can take two minutes. With a connection for each of them, the pool would soon be empty."""
    from datenstrecke.server import config

    held = []
    run = temporal.workflow_run

    async def workflow_run(*args, **options):
        held.append(config.alchemy.engine.pool.checkedout())
        return await run(*args, **options)

    monkeypatch.setattr(temporal, "workflow_run", workflow_run)
    await task_run(db_session, shop, "work", "inspect")
    assert held == [0]
