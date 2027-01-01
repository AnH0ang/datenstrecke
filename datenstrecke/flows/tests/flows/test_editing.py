import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.conftest import FLOW
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.connections.tests.types.web_service import serving
from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.tests.utils import CODE, PATH, folder_of, save
from datenstrecke.runs.tests.utils import build, edit
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_unsaved_edits_can_be_checked_and_previewed(shop, owner, inline, client_of):
    client = client_of(owner)
    overrides = {"flows/main.yaml": FLOW.replace("SUM(amount)", "SUM(amuont)")}
    checked = client.post(
        reverse("api:flows:check-run", args=["shop"], query={"env": "work"}), {"overrides": overrides}, format="json"
    ).json()
    assert checked["diagnostics"][0]["message"] == "Column amuont not found. Did you mean amount?"
    assert (checked["diagnostics"][0]["node"], checked["diagnostics"][0]["line"]) == ("sum_up", 22)
    overrides = {"flows/main.yaml": FLOW.replace("SUM(amount)", "MAX(amount)")}
    assert checked["schemas"]["orders"] == {"id": "Int64", "kind": "String", "amount": "Float64"}
    body = {"node": "sum_up", "ops": 1, "overrides": overrides}
    response = client.post(
        reverse("api:flows:preview-create", args=["shop"], query={"env": "work"}), body, format="json"
    )
    assert sorted(pl.read_ipc_stream(response.content)["amount"]) == [2.0, 3.0]
    body = {"node": "sum_up", "ops": 0, "column": "kind", "overrides": overrides}
    response = client.post(
        reverse("api:flows:preview-create", args=["shop"], query={"env": "work"}), body, format="json"
    )
    assert pl.read_ipc_stream(response.content).columns == ["value", "count"]
    refused = {"node": "totals", "overrides": {"steps/x.py": "import os"}}
    assert (
        client.post(
            reverse("api:flows:preview-create", args=["shop"], query={"env": "work"}), refused, format="json"
        ).status_code
        == 400
    )


def test_unsaved_code_runs_only_for_who_may_write_code(shop, owner, inline, client_of):
    developer, analyst = UserFactory(), UserFactory()
    BindingFactory(user=developer, role_name="developer", project=shop, environments="dev")
    BindingFactory(user=analyst, role_name="analyst", project=shop, environments="dev")
    preview = reverse("api:flows:preview-create", args=["shop"], query={"env": "work"})
    check = reverse("api:flows:check-run", args=["shop"], query={"env": "work"})
    body = {"node": "double", "overrides": {PATH: FLOW + CODE}}
    for address in (preview, check):
        refused = client_of(analyst).post(address, body, format="json")
        assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope code:write")
    response = client_of(developer).post(preview, body, format="json")
    assert sorted(pl.read_ipc_stream(response.content)["amount"]) == [2.0, 4.0, 6.0]
    assert client_of(developer).post(check, body, format="json").json()["diagnostics"] == []
    # Once it is saved, anybody who sees rows may run it.
    save(shop, owner, FLOW + CODE)
    body["overrides"][PATH] = (FLOW + CODE).replace("SUM(amount)", "MAX(amount)")
    assert client_of(analyst).post(preview, body, format="json").status_code == 200


POST = """
datasets:
  x:
    connection: api
    request: {method: POST, path: customers/7/delete, read_only: true}
transforms:
  y:
    type: query
    inputs: {data: x}
    ops: [{limit: 5}]
    outputs: {data: z}
"""


@pytest.mark.parametrize("environment", ["prod", "work"])
def test_nobody_changes_anything_in_a_service_with_a_flow_that_is_not_saved(shop, inline, client_of, environment):
    editor, viewer = UserFactory(), UserFactory()
    BindingFactory(user=editor, role_name="analyst", project=shop, environments="all")
    BindingFactory(user=viewer, role_name="viewer", project=shop, environments="all")
    query = {"env": environment}
    addresses = [reverse(f"api:flows:{name}", args=["shop"], query=query) for name in ("check-run", "preview-create")]
    with serving() as service:
        service.answer = lambda path, params, headers: [{"done": 1}]
        binding = {"type": "rest", "url": service.url, "allow_post": True}
        connection_set(project=shop, name="api", description="", bindings={"prod": binding, "dev": binding})
        checked = client_of(editor).post(addresses[0], {"overrides": {PATH: POST}}, format="json").json()
        assert (checked["diagnostics"], checked["schemas"]) == ([], {})
        for node in ("x", "y"):
            shown = client_of(editor).post(addresses[1], {"node": node, "overrides": {PATH: POST}}, format="json")
            assert (shown.status_code, "only a build" in shown.json()["errors"][0]["detail"]) == (400, True)
        refused = client_of(viewer).post(addresses[0], {"overrides": {PATH: POST}}, format="json")
        assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope flow:write")
        assert service.asked == []


def test_text_that_is_not_saved_runs_only_for_who_may_save_it(shop, inline, client_of):
    """It can ask the connections for anything, and an error repeats a piece of the answer."""
    viewer, operator = UserFactory(), UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop, environments="all")
    BindingFactory(user=operator, role_name="operator", project=shop, environments="all")
    body = {"node": "totals", "overrides": {PATH: FLOW.replace("SUM(amount)", "MAX(amount)")}}
    for user, name in ((viewer, "check-run"), (operator, "preview-create"), (operator, "profile-run")):
        address = reverse(f"api:flows:{name}", args=["shop"], query={"env": "work"})
        refused = client_of(user).post(address, body, format="json")
        assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope flow:write")
        assert client_of(user).post(address, {"node": "totals"}, format="json").status_code == 200


def test_the_state_of_the_graph_has_reasons(shop, owner, inline, client_of):
    build(shop, owner, inline)
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    checked = (
        client_of(owner)
        .post(reverse("api:flows:check-run", args=["shop"], query={"env": "work"}), {}, format="json")
        .json()
    )
    assert (checked["steps"]["sum_up"]["reason"], checked["steps"]["sum_up"]["outputs"]) == (
        "definition changed",
        ["totals"],
    )
    assert checked["steps"]["export"]["reason"] == "upstream rebuilt: totals"


def test_flow_tests_run_on_the_server(shop, owner, inline, client_of):
    files = [
        FileWrite(
            "tests/main.yaml", "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n"
        ),
        FileWrite("tests/in.csv", "id,kind,amount\n1,a,1.0\n2,a,2.0\n"),
        FileWrite("tests/out.csv", "kind,amount\na,4.0\n"),
    ]
    commit_create(project=shop, branch="work", message="Test", files=files, actor=owner)
    found = client_of(owner).post(reverse("api:flows:test-run", args=["shop"], query={"env": "work"})).json()["tests"]
    assert [(item["name"], item["transform"], item["passed"]) for item in found] == [("sums", "sum_up", False)]
    # An older commit has the tests that it had.
    before = repositories.commit_get(folder_of("shop"), "main").id
    older = reverse("api:flows:test-run", args=["shop"], query={"env": "work", "ref": before})
    assert client_of(owner).post(older).json() == {"tests": []}
    elsewhere = reverse("api:flows:test-run", args=["shop"], query={"env": "work", "ref": f"../shop/{before}"})
    assert client_of(owner).post(elsewhere).json()["errors"][0]["code"] == "unknown_ref"


DRAFT = {
    "tests/main.yaml": "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: fixtures/out.csv}\n",
    "tests/in.csv": "id,kind,amount\n1,a,1.0\n2,a,2.0\n",
    "tests/fixtures/out.csv": "kind,amount\na,3.0\n",
}


def test_a_flow_test_is_tried_before_it_is_saved(shop, owner, inline, client_of):
    client = client_of(owner)
    address = reverse("api:flows:test-run", args=["shop"], query={"env": "work"})

    def tried(**overrides):
        return client.post(address, {"overrides": {**DRAFT, **overrides}}, format="json").json()

    assert [(item["name"], item["passed"]) for item in tried()["tests"]] == [("sums", True)]
    # It runs on the flow as it is on the screen.
    found = tried(**{PATH: FLOW.replace("SUM(amount)", "MAX(amount)")})["tests"]
    assert (found[0]["passed"], "different" in found[0]["message"]) == (False, True)
    assert client.post(address).json() == {"tests": []}
    refused = tried(**{"steps/a.py": "import os"})["errors"][0]
    assert (refused["code"], "flow tests" in refused["detail"]) == ("invalid_path", True)


def test_a_flow_test_with_new_code_needs_the_scope_for_code(shop, inline, client_of):
    analyst = UserFactory()
    BindingFactory(user=analyst, role_name="analyst", project=shop, environments="dev")
    address = reverse("api:flows:test-run", args=["shop"], query={"env": "work"})
    assert client_of(analyst).post(address, {"overrides": DRAFT}, format="json").status_code == 200
    refused = client_of(analyst).post(address, {"overrides": {**DRAFT, PATH: FLOW + CODE}}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope code:write")


def test_a_flow_test_reads_no_file_outside_of_the_project(shop, owner, inline, client_of, tmp_path):
    (tmp_path / "other.csv").write_text("id,kind,amount\n1,secret,1.0\n")
    address = reverse("api:flows:test-run", args=["shop"], query={"env": "work"})
    for path in (str(tmp_path / "other.csv"), "../../../../other.csv"):
        text = DRAFT["tests/main.yaml"].replace("in.csv", path)
        body = {"overrides": {**DRAFT, "tests/main.yaml": text}}
        [found] = client_of(owner).post(address, body, format="json").json()["tests"]
        assert (found["passed"], found["message"]) == (False, f"{path} is not a file of the project")


def test_the_columns_of_a_sample_come_with_steps_that_fit(shop, owner, inline, client_of):
    address = reverse("api:flows:profile-run", args=["shop"], query={"env": "work"})
    body = {"node": "sum_up", "ops": 0, "sample": {"kind": "filter", "by": "kind = 'a'"}}
    found = client_of(owner).post(address, body, format="json").json()
    kind = next(column for column in found["columns"] if column["name"] == "kind")
    assert (found["rows"], kind["histogram"]) == (2, [{"label": "a", "count": 2}])
    assert [(item["title"], item["op"]) for item in kind["suggestions"]] == [("Drop the column", {"drop": ["kind"]})]
    viewer = UserFactory()
    BindingFactory(user=viewer, role_name="viewer", project=shop, environments="all")
    assert client_of(viewer).post(address, body, format="json").status_code == 403
    preview = reverse("api:flows:preview-create", args=["shop"], query={"env": "work"})
    response = client_of(owner).post(preview, body, format="json")
    assert pl.read_ipc_stream(response.content)["id"].to_list() == [1, 3]


def test_a_profile_has_nothing_to_say_about_what_is_infinite(shop, owner, inline, client_of):
    edit(shop, owner, "SUM(amount)", "SUM(amount) / 0")
    address = reverse("api:flows:profile-run", args=["shop"], query={"env": "work"})
    found = client_of(owner).post(address, {"node": "sum_up"}, format="json").json()
    amount = next(column for column in found["columns"] if column["name"] == "amount")
    assert (amount["max"], amount["mean"], amount["histogram"]) == (None, None, [])
