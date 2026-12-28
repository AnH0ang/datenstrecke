"""Fixtures for the server's tests. The engine's tests do not touch them."""

import asyncio
import inspect
import io
import os
import sys
from collections.abc import Callable, Iterator
from contextlib import chdir, redirect_stdout, suppress
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import Mock, patch

import pytest

if TYPE_CHECKING:
    from rest_framework.test import APIClient

    from datenstrecke.projects.models import Project
    from datenstrecke.users.models import User


@pytest.fixture(scope="session")
def django_db_modify_db_settings() -> Iterator[None]:
    """A Postgres in memory for each pytest worker, started by the first test that needs a database."""
    from django.conf import settings
    from testcontainers.community.postgres import PostgresContainer

    from config.env import env

    container = PostgresContainer("postgres:18").with_command("-c fsync=off").with_tmpfs_mount("/var/lib/postgresql")
    with container as postgres:
        settings.DATABASES["default"].update(env.db_url_config(postgres.get_connection_url(driver=None)))
        yield


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup: None, django_db_blocker: Any) -> None:
    """The preset roles are the same for every test, so each worker writes them once, outside of any transaction."""
    from datenstrecke.access.services import roles_setup

    with django_db_blocker.unblock():
        roles_setup()


@pytest.fixture
def roles(db: None) -> None:
    """The preset roles, which `django_db_setup` has written."""


@pytest.fixture
def owner(roles: None) -> "User":
    from datenstrecke.access.services import instance_admin_ensure
    from datenstrecke.users.tests.factories import UserFactory

    user = UserFactory(email="owner@example.com", first_name="Olga")
    instance_admin_ensure(user=user)
    return user


@pytest.fixture
def providers(settings: Any) -> None:
    """Every provider is configured: the one of the company, Google, GitLab and GitHub."""
    keys = {"client_id": "x", "secret": "y"}
    company = {**settings.OIDC_APP, "settings": {"server_url": "https://login.test"}}
    settings.SOCIALACCOUNT_PROVIDERS = {
        "openid_connect": {
            "OAUTH_PKCE_ENABLED": True,
            "APPS": [{**app, **keys} for app in (company, settings.GOOGLE_APP, settings.GITLAB_APP)],
        },
        "github": {"OAUTH_PKCE_ENABLED": True, "APPS": [{**settings.GITHUB_APP, **keys}]},
    }


@pytest.fixture(scope="session")
def environments(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One folder for all tests of a worker, because the engine's subprocess keeps its compiled modules in it."""
    return tmp_path_factory.mktemp("environments")


@pytest.fixture
def server(settings: Any, tmp_path: Path, environments: Path) -> Path:
    """Folders of their own for one test."""
    settings.DATENSTRECKE_STORE = str(tmp_path / "store")
    settings.REPOS_DIR = tmp_path / "repos"
    settings.LOCAL_DATA_DIR = tmp_path / "data"
    settings.ENVIRONMENTS_DIR = environments
    settings.MLFLOW_TRACKING_URI = f"sqlite:///{tmp_path / 'mlflow.db'}"
    return tmp_path


@pytest.fixture
def shop(server: Path, owner: "User") -> "Project":
    """A project that reads a file, sums it up and writes the sums to a file, with a branch called `work`."""
    import polars as pl

    from datenstrecke.connections.services import connection_set
    from datenstrecke.projects import repositories
    from datenstrecke.projects.services.branches import branch_create
    from datenstrecke.projects.services.projects import project_create

    project = project_create(slug="shop", actor=owner)
    folder = project.data_folder / "files"
    folder.mkdir(parents=True)
    pl.DataFrame({"id": [1, 2, 3], "kind": ["a", "b", "a"], "amount": [1.0, 2.0, 3.0]}).write_parquet(
        folder / "orders.parquet"
    )
    bindings = {"prod": {"type": "local", "root": "files"}, "dev": {"type": "local", "root": "files"}}
    connection_set(project=project, name="files", description="", bindings=bindings)
    repositories.commit_write("shop", "main", {"flows/main.yaml": FLOW}, "Add a flow", "Olga", "owner@example.com")
    branch_create(project=project, name="work")
    return project


FLOW = """\
datasets:
  orders:
    connection: files
    path: orders.parquet

  totals:
    checks:
      - unique: [kind]

  out:
    connection: files
    path: out/totals.parquet

transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - group_by:
          by: [kind]
          agg: {amount: SUM(amount)}

  export:
    type: sync
    inputs: {data: totals}
    outputs: {data: out}
"""


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """The engine runs in this process, because one of its own takes half a second to start.

    `runs/tests/flows/test_process.py` replaces this fixture and starts the process, as a worker does.
    """
    from datenstrecke.engine.runtime import main
    from datenstrecke.integrations import runtime

    def process_wait(
        command: list[str], folder: Path, environment: dict[str, str], beat: object, output: Callable[[str], None]
    ) -> tuple[int, str]:
        printed = io.StringIO()
        with patch.dict(os.environ, environment, clear=True), chdir(folder), redirect_stdout(printed):
            main(command[-1])
        output(printed.getvalue())
        return 0, printed.getvalue()

    monkeypatch.setattr(runtime, "process_wait", process_wait)


@pytest.fixture
def inline(monkeypatch: pytest.MonkeyPatch, server: Path, engine: None) -> Callable[[str], str]:
    """Temporal replaced by plain calls."""
    from datenstrecke.flows import services as flows
    from datenstrecke.integrations import runtime, temporal
    from datenstrecke.runs.services import nodes, runs

    schedules: dict[str, dict[str, Any]] = {}
    monkeypatch.setattr(runtime, "environment_ensure", lambda checkout, beat=None: Path(sys.executable))
    # The process gets nothing of this environment, so coverage has to be told to measure it as well.
    environment = runtime.process_environment
    coverage = {name: value for name, value in os.environ.items() if name == "COVERAGE_PROCESS_CONFIG"}
    monkeypatch.setattr(runtime, "process_environment", lambda *args: {**environment(*args), **coverage})
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [{"identity": "test", "seen_at": ""}])
    monkeypatch.setattr(temporal, "schedule_set", lambda id, **values: schedules.update({id: values}))
    monkeypatch.setattr(temporal, "schedule_delete", lambda id: schedules.pop(id))
    monkeypatch.setattr(temporal, "schedule_list", lambda prefix: dict.fromkeys(schedules))
    monkeypatch.setattr(temporal, "workflow_start", lambda name, *args, **options: None)
    monkeypatch.setattr(temporal, "workflow_signal", lambda id, signal, *args: None)
    monkeypatch.setattr(
        temporal,
        "workflow_run",
        lambda name, request, **options: flows.task_execute(request=request, beat=lambda: None),
    )

    def walk(run_id: str) -> str:
        """What the workflow does, one step after the other."""
        outcomes: dict[str, str] = {}
        for step in runs.run_plan(run_id=run_id, beat=lambda: None):
            if all(outcomes[need] == "good" for need in step.needs):
                outcomes[step.node] = nodes.node_execute(run_id=run_id, node=step.node, beat=lambda: None)
            else:
                outcomes[step.node] = "skipped"
        if "waiting" in outcomes.values():
            return "waiting"
        return runs.run_finish(run_id=run_id, cancelled=False)

    walk.schedules = schedules  # type: ignore[attr-defined]
    return walk


@pytest.fixture
def stand_ins(settings: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Mock]:
    """The real workflows and workers on a Temporal server of their own, with a mock in the place of every activity.

    A test says what an activity answers with `stand_ins.node_execute.return_value`, and finds in
    `stand_ins.mock_calls` what the workflows asked for. The SDK downloads the server (about 120 MB) to the
    temporary folder when it is not there yet.
    """
    from temporalio import activity
    from temporalio.exceptions import ApplicationError as ActivityFailure
    from temporalio.testing import WorkflowEnvironment

    from datenstrecke.integrations import temporal

    stand_ins, collected = Mock(), temporal.collected

    def stand_in(real: Callable) -> Callable:
        @activity.defn(name=real.__name__)
        def execute(*args: Any) -> Any:
            try:
                inspect.signature(real).bind(*args)
                answer = getattr(stand_ins, real.__name__)(*args)
                assert not isinstance(answer, Mock), "The test does not say what it answers"
            except (AssertionError, StopIteration, TypeError) as error:
                # Temporal would try again for ever, and the test would not end.
                raise ActivityFailure(f"Unexpected call of {real.__name__}{args}", non_retryable=True) from error
            return answer

        return execute

    def replaced(module: str, attribute: str) -> list[Any]:
        found = collected(module, attribute)
        return [stand_in(real) for real in found] if module == "activities" else found

    async def start() -> tuple[WorkflowEnvironment, list[asyncio.Task[None]]]:
        server = await WorkflowEnvironment.start_local(dev_server_startup_timeout=timedelta(minutes=1))
        settings.TEMPORAL_ADDRESS = server.client.service_client.config.target_host
        pools = (temporal.DEFAULT, temporal.INTERACTIVE)
        return server, [asyncio.create_task(temporal.worker_run(pool=pool)) for pool in pools]

    async def stop() -> None:
        async with server:
            for worker in workers:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker

    monkeypatch.setattr(temporal, "collected", replaced)
    monkeypatch.setattr(temporal, "CLIENTS", [])
    server, workers = temporal.waited(start(), timeout=300)
    yield stand_ins
    temporal.waited(stop(), timeout=60)


@pytest.fixture
def client_of() -> "Callable[[User], APIClient]":
    from rest_framework.test import APIClient

    def make(user: "User") -> APIClient:
        client = APIClient()
        client.force_login(user)
        return client

    return make
