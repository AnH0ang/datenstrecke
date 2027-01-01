"""Two projects: `shop` shares its `totals` with `finance`, which reads them without a copy."""

from datetime import timedelta
from pathlib import Path

import polars as pl
import pytest
from django.urls import reverse
from django.utils import timezone

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.catalog.selectors.search import catalog_search
from datenstrecke.catalog.selectors.sharing import Reader, reader_list, shared_list
from datenstrecke.catalog.tests.utils import READS, commit, problems, rows, shared
from datenstrecke.connections.types.shared import SharedDatasets
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.plans import plan_create
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.services.copies import project_copy
from datenstrecke.projects.services.projects import project_create, project_delete
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Pointer, Run, Snapshot
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.services import nodes, runs
from datenstrecke.runs.services.contracts import contract_get
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.services.snapshots import snapshots_collect
from datenstrecke.runs.services.triggers import trigger_account_get
from datenstrecke.runs.services.watches import trigger_look
from datenstrecke.runs.tests.utils import build, edit, statuses
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def finance(shop, owner, inline):
    """`shop` is built in `prod`, and `finance` names the dataset but has not built anything."""
    shared("shop", "totals", "[finance]")
    build(shop, owner, inline, environment="prod")
    project = project_create(slug="finance", actor=owner)
    commit("finance", READS)
    return project


def orders_change(shop, amounts: list[float]) -> None:
    file = shop.data_folder / "files/orders.parquet"
    pl.DataFrame({"id": [*range(len(amounts))], "kind": ["a"] * len(amounts), "amount": amounts}).write_parquet(file)


# ------------------------------------------------------------------ reading


def test_a_dataset_is_read_in_place_and_is_stale_when_the_other_project_builds_it_again(shop, finance, owner, inline):
    assert problems(finance) == []
    run = build(finance, owner, inline, environment="prod")
    assert statuses(run) == {"sales": "inlined", "biggest": "built"}
    assert rows(finance, "top")["amount"].to_list() == [4.0, 2.0]
    assert not Snapshot.objects.filter(project=finance, node="sales").exists()
    assert statuses(build(finance, owner, inline, environment="prod"))["biggest"] == "reused"
    # The same rows from another build of `shop` are no news.
    build(shop, owner, inline, environment="prod")
    assert statuses(build(finance, owner, inline, environment="prod"))["biggest"] == "reused"
    orders_change(shop, [7.0])
    build(shop, owner, inline, environment="prod")
    plan = plan_create(project=finance, environment="prod", targets=[], force=False, params={}, run_date=None)
    assert {step["node"]: step["reason"] for step in plan["steps"]}["biggest"] == "upstream changed: sales"
    build(finance, owner, inline, environment="prod")
    assert rows(finance, "top")["amount"].to_list() == [7.0]


def test_a_branch_reads_what_prod_of_the_other_project_holds(shop, finance, owner, inline):
    """What `shop` tries out on a branch is nobody else's business."""
    repositories.branch_create(folder_of("finance"), "try", "main")
    edit(shop, owner, "SUM(amount)", "SUM(amount) * 100")
    build(shop, owner, inline)
    build(finance, owner, inline, environment="try")
    assert rows(finance, "top", "try")["amount"].to_list() == [4.0, 2.0]


def test_a_run_reads_one_snapshot_from_its_first_step_to_its_last(shop, finance, owner, inline):
    """`shop` builds between two steps, and its collector cleans up."""
    second = "  smallest: {type: query, inputs: {data: sales}, outputs: {data: low}, ops: [{sort: [amount]}]}\n"
    commit("finance", READS + "\n" + second)
    shop.keep_snapshots, shop.keep_days = 1, 0
    shop.save()
    run = runs.run_create(project=finance, environment="prod", actor=owner)
    steps = runs.run_plan(run_id=str(run.id), beat=lambda: None)
    assert len(steps) == 2
    nodes.node_execute(run_id=str(run.id), node=steps[0].node, beat=lambda: None)
    for amount in (7.0, 8.0):
        orders_change(shop, [amount])
        build(shop, owner, inline, environment="prod")
    later = timezone.now() + timedelta(days=1)
    snapshots_collect(project=shop, now=later)
    nodes.node_execute(run_id=str(run.id), node=steps[1].node, beat=lambda: None)
    assert sorted(rows(finance, "top")["amount"]) == sorted(rows(finance, "low")["amount"]) == [2.0, 4.0]
    # Once the run is over, nothing needs the old one any more.
    before = shop.snapshots.filter(node="totals").count()
    runs.run_finish(run_id=str(run.id), cancelled=False)
    snapshots_collect(project=shop, now=later)
    assert shop.snapshots.filter(node="totals").count() == before - 1
    assert Run.objects.get(id=run.id).status == "succeeded"


def test_a_copy_can_be_kept_and_checked(shop, finance, owner, inline):
    commit("finance", READS.replace("shop/totals\n", "shop/totals\n    checks: [{row_count: {min: 1}}]\n"))
    assert any("Checks need a snapshot. Set `stored: true`" in text for text in problems(finance))
    kept = "shop/totals\n    stored: true\n    checks: [{row_count: {min: 1}}]\n"
    commit("finance", READS.replace("shop/totals\n", kept))
    assert problems(finance) == []
    assert statuses(build(finance, owner, inline, environment="prod")) == {"sales": "built", "biggest": "built"}
    assert rows(finance, "sales").equals(rows(shop, "totals"))


# ------------------------------------------------------------------ the rights


@pytest.mark.parametrize("asked", ["shop/orders", "shop/nothing", "nowhere/totals", "secret/totals"])
def test_what_is_not_shared_looks_like_what_does_not_exist(shop, finance, owner, inline, asked):
    """`secret` is a project that shares its `totals` with somebody else."""
    project_create(slug="secret", actor=owner)
    commit(
        "secret",
        repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0].replace("[finance]", "[somebody]"),
    )
    commit("finance", READS.replace("shop/totals", asked))
    expected = f"No project shares {asked} with this one. Its project has to name this one in `shared`, on main"
    assert problems(finance) == [expected]
    with pytest.raises(ApplicationError, match="No project shares"):
        task_run(project=finance, environment="prod", task="preview", preview={"node": "sales"}, frame="x")
    run = build(finance, owner, inline, environment="prod")
    assert (run.status, run.error) == ("failed", expected)


def test_only_main_decides(shop, finance, owner, inline):
    """A branch of `shop` can neither share nor take back, and a project that is named by nobody gets nothing."""
    other = project_create(slug="other", actor=owner)
    commit("other", READS)
    assert "No project shares" in problems(other)[0]
    edit(shop, owner, "  totals:\n", "  totals:\n    shared: true\n")
    assert "No project shares" in problems(other)[0]
    assert [item.project for item in shared_list(project=finance)] == ["shop"]
    assert shared_list(project=other) == []
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    commit("shop", flow.replace("shared: [finance]", "shared: true"))
    assert problems(other) == []
    commit("shop", flow.replace("    shared: [finance]\n", ""))
    assert "No project shares" in problems(finance)[0]


def test_a_project_loses_its_right_at_once(shop, finance, owner, inline):
    """Also in the middle of a run."""
    run = runs.run_create(project=finance, environment="prod", actor=owner)
    [step] = runs.run_plan(run_id=str(run.id), beat=lambda: None)
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    commit("shop", flow.replace("    shared: [finance]\n", ""))
    assert nodes.node_execute(run_id=str(run.id), node=step.node, beat=lambda: None) == "failed"
    assert "No project shares shop/totals" in run.nodes.get(node="biggest").error


def test_a_connection_cannot_pretend_to_be_shared_datasets(shop, owner, client_of):
    """Its settings name files, so whoever could make one could read any file of the server."""
    assert "shared" not in SharedDatasets.__mro__[1].registry
    body = {"prod": {"type": "shared", "snapshots": {"a/b": {"fingerprint": "x", "file": "/etc/passwd"}}}}
    answer = client_of(owner).post(reverse("api:connections:connection-set", args=["shop", "x"]), body, format="json")
    assert answer.json()["errors"][0]["code"] == "unknown_type"


def test_the_list_shows_what_is_shared_and_takes_a_role(shop, finance, client_of, owner):
    address = reverse("api:catalog:shared-list", args=["finance"])
    [found] = client_of(owner).get(address).json()["datasets"]
    assert (found["project"], found["dataset"], found["rows"], found["trust"]) == ("shop", "totals", 2, None)
    assert [(column["name"], column["type"]) for column in found["columns"]] == [
        ("kind", "String"),
        ("amount", "Float64"),
    ]
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    assert client_of(user).get(address).status_code == 403


# ------------------------------------------------------------------ what counts on it


def test_a_shared_dataset_keeps_its_columns_without_a_second_person(shop, finance, owner, inline):
    repositories.merge(
        folder_of("shop"), source="main", target="work", message="Update", author="Olga", email="owner@example.com"
    )
    edit(shop, owner, "agg: {amount: SUM(amount)}", "agg: {total: SUM(amount)}")
    with pytest.raises(ApplicationError, match="totals is read by finance and loses the column amount") as refused:
        branch_publish(project=shop, branch="work", build=False, actor=owner)
    assert refused.value.code == "contract_broken"


@pytest.mark.parametrize(
    ("old", "new", "text"),
    [
        ("    shared: [finance]\n", "", "totals is read by finance and would no longer be shared with it"),
        ("shared: [finance]", "shared: [other]", "totals is read by finance and would no longer be shared with it"),
        ("shared: [finance]", "shared: [finance, other]", None),
        ("shared: [finance]", "shared: true", None),
    ],
)
def test_taking_a_dataset_back_from_its_readers_needs_somebody_else(shop, finance, owner, inline, old, new, text):
    repositories.merge(
        folder_of("shop"), source="main", target="work", message="Update", author="Olga", email="owner@example.com"
    )
    edit(shop, owner, old, new)
    assert [breach.text for breach in contract_get(project=shop, branch="work").breaches] == ([text] if text else [])


def test_a_renamed_dataset_is_gone_for_its_readers(shop, finance, owner, inline, client_of):
    repositories.merge(
        folder_of("shop"), source="main", target="work", message="Update", author="Olga", email="owner@example.com"
    )
    flow = repositories.file_read(folder_of("shop"), "work", "flows/main.yaml")[0]
    commit("shop", flow.replace("totals", "sums"), branch="work")
    address = reverse("api:runs:contract-get", args=["shop"], query={"branch": "work"})
    [found] = client_of(owner).get(address).json()["breaches"]
    assert (found["dataset"], found["column"], found["certified"]) == ("totals", "", False)
    assert (found["readers"], found["unshared"]) == (["finance"], False)


def test_the_project_sees_who_reads(shop, finance, owner, client_of):
    assert reader_list(project=shop) == [Reader("totals", "finance", "sales")]
    assert reader_list(project=finance) == []
    dataset = client_of(owner).get(reverse("api:runs:node-get", args=["shop", "totals"], query={"env": "prod"})).json()
    assert dataset["readers"] == [{"project": "finance", "name": "sales"}]
    assert dataset["state"]["shared_with"] == ["finance"]
    # Whoever names it without the right to is no reader.
    project_create(slug="other", actor=owner)
    commit("other", READS)
    listed = client_of(owner).get(reverse("api:catalog:reader-list", args=["shop"])).json()["readers"]
    assert listed == [{"dataset": "totals", "project": "finance", "name": "sales"}]


def test_a_project_with_readers_is_not_deleted_by_the_way(shop, finance, owner, inline, client_of):
    with pytest.raises(ApplicationError, match="finance read datasets that shop shares") as refused:
        project_delete(project=shop)
    assert refused.value.code == "has_readers"
    client, address = client_of(owner), reverse("api:projects:project-delete", args=["shop"])
    assert client.post(address, {"confirm": "shop"}, format="json").status_code == 400
    assert client.post(address, {"confirm": "shop", "despite_readers": True}, format="json").status_code == 200
    assert "No project shares shop/totals" in problems(finance)[0]


def test_a_copy_of_a_reader_is_not_let_in(shop, finance, owner, client_of):
    copied = project_copy(source=finance, slug="finance2", description="", data=False, actor=owner)
    assert copied.not_shared == ["shop/totals"]
    assert "No project shares" in problems(copied.project)[0]
    # A copy of the project that shares is a project of its own, with nothing built.
    again = project_copy(source=shop, slug="shop2", description="", data=False, actor=owner)
    assert again.not_shared == []
    assert [(item.project, item.rows) for item in shared_list(project=finance)] == [("shop", 2), ("shop2", None)]


# ------------------------------------------------------------------ circles


def test_a_dataset_cannot_be_made_of_itself(shop, finance, owner, inline):
    """Two projects may read from each other, but not in a circle."""
    commit("finance", READS.replace("datasets:\n", "datasets:\n  top:\n    shared: [shop]\n\n"))
    build(finance, owner, inline, environment="prod")
    harmless = "datasets:\n  best:\n    dataset: finance/top\n"
    assert problems(shop, **{"flows/more.yaml": harmless}) == []
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    circle = flow.replace("connection: files\n    path: orders.parquet", "dataset: finance/top")
    assert circle != flow
    [problem] = problems(shop, **{"flows/main.yaml": circle})
    assert problem == "finance/top is made of totals of this project, so orders would be made of itself"


def test_a_circle_through_three_projects_is_found(shop, finance, owner, inline):
    commit("finance", READS.replace("datasets:\n", "datasets:\n  top:\n    shared: [other]\n\n"))
    other = "datasets:\n  got:\n    dataset: finance/top\n    stored: true\n    shared: [shop]\n"
    project_create(slug="other", actor=owner)
    commit("other", other)
    build(finance, owner, inline, environment="prod")
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    circle = flow.replace("connection: files\n    path: orders.parquet", "dataset: other/got")
    [problem] = problems(shop, **{"flows/main.yaml": circle})
    assert problem.startswith("other/got is made of totals of this project")


# ------------------------------------------------------------------ what else looks at datasets


def test_a_trigger_starts_when_the_other_project_has_built(shop, finance, owner, inline):
    manifest = repositories.file_read(folder_of("finance"), "main", "datenstrecke.yaml")[0]
    trigger = "triggers:\n  news: {watch: {datasets: [sales]}, build: [top]}\n"
    commit("finance", f"{manifest}\n{trigger}", "datenstrecke.yaml")
    assert problems(finance) == []
    trigger_account_get(project=finance)

    def look():
        return trigger_look(slug="finance", name="news", now=timezone.now(), beat=lambda: None)

    assert look().run is None
    build(shop, owner, inline, environment="prod")
    assert look().run is None
    orders_change(shop, [7.0])
    build(shop, owner, inline, environment="prod")
    assert look().run


def test_the_age_is_the_one_of_the_other_project(shop, finance, owner, inline):
    commit("finance", READS.replace("shop/totals\n", "shop/totals\n    max_age: 2h\n"))
    assert problems(finance) == []
    for hours, outdated in ((1, False), (3, True)):
        states = node_state_list(project=finance, environment="prod", now=timezone.now() + timedelta(hours=hours))
        [state] = [item for item in states if item.node == "sales"]
        assert (state.outdated, state.columns, state.dataset) == (outdated, ["kind", "amount"], "shop/totals")


def test_a_reader_is_told_when_the_dataset_is_deprecated(shop, finance, owner):
    flow = repositories.file_read(folder_of("shop"), "main", "flows/main.yaml")[0]
    commit("shop", flow.replace("shared: [finance]", "shared: [finance]\n    trust: deprecated\n    instead: out"))
    assert problems(finance) == ["shop/totals is deprecated. Use shop/out instead"]


def test_the_page_of_the_dataset_shows_what_it_is(finance, owner, client_of):
    address = reverse("api:runs:node-get", args=["finance", "sales"], query={"env": "prod"})
    found = client_of(owner).get(address).json()
    assert (found["state"]["snapshot"], found["state"]["origin"]["rows"]) == (None, 2)
    assert found["place"] == {"connection": "", "target": "shop/totals", "mode": "replace", "written": False}
    assert [column["name"] for column in found["columns"]] == ["kind", "amount"]


def test_the_search_finds_it_by_its_columns_and_by_where_it_comes_from(shop, finance, owner):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=finance)

    def names(text):
        return [(item.kind, item.project, item.name) for item in catalog_search(user=user, text=text, limit=8)]

    assert names("amount") == [("column", "finance", "amount")]
    assert names("shop/totals") == [("table", "finance", "sales")]
    assert names("totals export") == []


def test_a_dataset_that_nobody_has_built_yet_says_so(shop, owner, inline):
    shared("shop", "totals", "[finance]")
    project = project_create(slug="finance", actor=owner)
    commit("finance", READS)
    assert problems(project) == ["shop/totals has no snapshot in prod yet"]
    [found] = shared_list(project=project)
    assert (found.rows, found.columns) == (None, [])


def test_no_error_says_where_another_project_keeps_its_data(shop, finance, server, owner, inline, client_of):
    """Its snapshot is gone, maybe because somebody has cleaned the disk by hand."""
    store, pointer = store_open(folder_of("shop")), Pointer.objects.get(project=shop, node="totals", environment="prod")
    store.delete(store.folder("totals", pointer.fingerprint))
    said = problems(finance)
    asked = reverse("api:explorations:row-list", args=["finance", "sales"], query={"env": "prod"})
    said.append(client_of(owner).post(asked, {}, format="json").json()["errors"][0]["detail"])
    run = build(finance, owner, inline, environment="prod")
    said.append(run.nodes.get(node="biggest").error)
    assert said == ["The snapshot of shop/totals is gone. Its project has to build it again"] * 3
    logs = "".join(
        path.read_text() for path in (server / "store" / finance.folder / ".server/logs").rglob("*") if path.is_file()
    )
    assert ("is gone" in logs, "data-" in logs, shop.folder in logs) == (True, False, False)


def test_the_files_stay_where_they_are(finance, server: Path, owner, inline):
    build(finance, owner, inline, environment="prod")
    assert not (server / "store" / finance.folder / "sales").exists()
