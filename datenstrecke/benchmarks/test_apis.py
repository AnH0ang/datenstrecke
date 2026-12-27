"""Whole requests against a project with a long history, from the sign-in to the JSON."""

from itertools import count
from typing import Any

import pytest
from django.urls import reverse
from pytest_benchmark.fixture import BenchmarkFixture
from rest_framework.test import APIClient

from datenstrecke.benchmarks.history import history_make
from datenstrecke.engine.workspace import Workspace
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.models import User

FLOW = "flows/region_1.yaml"
REQUESTS: dict[str, tuple[str, list[str], dict[str, str]]] = {
    "graph-get": ("flows", ["shop"], {"ref": "work"}),
    "change-get": ("projects", ["shop"], {"branch": "work"}),
    "check-list": ("runs", ["shop"], {"env": "work"}),
    "node-get": ("runs", ["shop", "spend_5"], {"env": "work"}),
    "node-list": ("runs", ["shop"], {"env": "work"}),
    "run-list": ("runs", ["shop"], {"env": "work"}),
}
"""By the name of the address: its app, its arguments and its query."""


@pytest.fixture
def client(server: Any, owner: User, files: dict[str, str], built: Workspace) -> APIClient:
    """Somebody who is signed in, and the project `shop` with 20 runs on the branch `work`."""
    project = ProjectFactory(slug="shop")
    repositories.repository_create("shop")
    repositories.commit_write("shop", "main", files, "Create the project", "Olga", owner.email)
    repositories.branch_create("shop", "work", "main")
    edited = files[FLOW].replace("1.19", "1.07")
    repositories.commit_write("shop", "work", {FLOW: edited}, "Edit a flow", "Olga", owner.email)
    history_make(project=project, environment="work", workspace=built, actor=owner, runs=20)
    client = APIClient()
    client.force_login(owner)
    return client


@pytest.mark.parametrize("operation", REQUESTS)
def test_get(benchmark: BenchmarkFixture, client: APIClient, operation: str) -> None:
    app, arguments, query = REQUESTS[operation]
    response = benchmark(client.get, reverse(f"api:{app}:{operation}", args=arguments), query)
    assert response.status_code == 200


def test_get_run(benchmark: BenchmarkFixture, client: APIClient) -> None:
    run = Project.objects.get(slug="shop").runs.latest("created_at")
    response = benchmark(client.get, reverse("api:runs:run-get", args=["shop", run.id]), {"env": "work"})
    assert len(response.json()["nodes"]) == 60


def test_get_projects(benchmark: BenchmarkFixture, client: APIClient) -> None:
    ProjectFactory.create_batch(19)
    response = benchmark(client.get, reverse("api:projects:project-list"))
    assert response.status_code == 200


def test_save_flow(benchmark: BenchmarkFixture, client: APIClient, files: dict[str, str]) -> None:
    """A commit from the Studio. Every round saves a text that is new."""
    address, numbers = reverse("api:projects:commit-create", args=["shop"]), count(100)

    def edit() -> tuple[tuple[str, dict[str, Any]], dict[str, str]]:
        _, digest = repositories.file_read("shop", "work", FLOW)
        content = files[FLOW].replace("1.19", f"1.{next(numbers)}")
        body = {
            "branch": "work",
            "message": "Edit",
            "files": [{"path": FLOW, "content": content, "base_hash": digest}],
        }
        return (address, body), {"format": "json"}

    response = benchmark.pedantic(client.post, setup=edit, rounds=20)
    assert response.json()["changed"]
