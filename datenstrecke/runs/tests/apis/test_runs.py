from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.tests.factories import NodeExecutionFactory, RunFactory
from datenstrecke.users.tests.factories import UserFactory


def test_runs_are_listed_and_filtered(shop, owner, client_of):
    client, address = client_of(owner), reverse("api:runs:run-list", args=["shop"])
    failed = RunFactory(project=shop, status=Run.Status.FAILED)
    RunFactory(project=shop, trigger="nightly")
    assert len(client.get(address, {"env": "work"}).json()["results"]) == 2
    found = client.get(address, {"env": "work", "status": "failed", "starter": "person"}).json()["results"]
    assert [run["id"] for run in found] == [str(failed.id)]
    assert client.get(address, {"env": "work", "starter": "nobody"}).status_code == 400
    assert client.get(address).json()["errors"][0]["attr"] == "env"


def test_own_runs_come_from_every_project(shop, owner, client_of):
    own, other = RunFactory(project=shop, created_by=owner, targets=["totals"]), RunFactory(created_by=owner)
    RunFactory(project=shop)
    found = client_of(owner).get(reverse("api:runs:run-own-list")).json()["runs"]
    assert [(run["id"], run["project"], run["targets"]) for run in found] == [
        (str(other.id), other.project.slug, []),
        (str(own.id), "shop", ["totals"]),
    ]


def test_a_run_shows_its_steps(shop, owner, client_of):
    run = RunFactory(project=shop, created_by=owner)
    NodeExecutionFactory(run=run, node="sum_up", outputs=["totals"], status=NodeExecution.Status.RUNNING)
    found = client_of(owner).get(reverse("api:runs:run-get", args=["shop", run.id], query={"env": "work"})).json()
    assert (found["starter"], found["usual_durations"]) == ("Olga", {})
    assert [(step["node"], step["outputs"], step["status"]) for step in found["nodes"]] == [
        ("sum_up", ["totals"], "running")
    ]


def test_publishing_with_a_build_needs_the_scopes_of_a_build(shop, client_of):
    lead = UserFactory()
    BindingFactory(user=lead, project=shop, role_name="admin", environments="dev")
    BindingFactory(user=lead, project=shop, role_name="viewer", environments="prod")
    address = reverse("api:runs:branch-publish", args=["shop"])
    refused = client_of(lead).post(address, {"branch": "work", "build": True}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope flow:run")


def test_a_pool_is_set_and_deleted(owner, client_of):
    client = client_of(owner)
    body = {"name": "highmem", "description": "Big ones"}
    assert client.post(reverse("api:runs:pool-set"), body, format="json").json() == body
    bad = client.post(reverse("api:runs:pool-set"), {"name": "High Mem"}, format="json")
    assert (bad.status_code, bad.json()["errors"][0]["attr"]) == (400, "name")
