"""Fixtures for every test: a project on the server, and a project folder for what needs no server."""

import io
import os
import shutil
import sys
from collections.abc import Callable, Iterator
from contextlib import chdir, redirect_stdout
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import polars as pl
import pytest
from django.utils import translation

from datenstrecke.learning.tracking import Tracker
from datenstrecke.projects.templates.bakery_data import bakery_seed
from datenstrecke.projects.templates.bikeshare_data import bikeshare_seed
from datenstrecke.projects.templates.churn_data import churn_seed
from datenstrecke.projects.tests.folders import EXAMPLES, MANIFEST, Folder

if TYPE_CHECKING:
    from rest_framework.test import APIClient

    from datenstrecke.projects.models import Project
    from datenstrecke.users.models import User


@pytest.fixture(autouse=True)
def language() -> Iterator[None]:
    """A request in another language leaves its thread in that one. The next request sets its own, a test does not."""
    yield
    translation.deactivate()


@pytest.fixture(scope="session")
def django_db_modify_db_settings() -> Iterator[None]:
    """A Postgres in memory for each pytest worker, started by the first test that needs a database."""
    from django.conf import settings
    from testcontainers.community.postgres import PostgresContainer
    from testcontainers.core.config import testcontainers_config

    from config.env import env

    # Look ten times a second whether it is ready, and not once. It still has two minutes.
    testcontainers_config.sleep_time, testcontainers_config.max_tries = 0.1, 1200
    container = PostgresContainer("postgres:18").with_command("-c fsync=off").with_tmpfs_mount("/var/lib/postgresql")
    with container as postgres:
        settings.DATABASES["default"].update(env.db_url_config(postgres.get_connection_url(driver=None)))
        yield


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup: None, django_db_blocker: Any) -> None:
    """The preset roles are the same for every test, so each worker writes them once, outside of any transaction."""
    from datenstrecke.access.services.roles import roles_setup

    with django_db_blocker.unblock():
        roles_setup()


@pytest.fixture
def roles(db: None) -> None:
    """The preset roles, which `django_db_setup` has written."""


@pytest.fixture
def owner(roles: None) -> "User":
    from datenstrecke.access.services.administrators import instance_admin_ensure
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
def environments(tmp_path_factory: pytest.TempPathFactory, pytestconfig: pytest.Config) -> Path:
    """One folder for all tests of a worker, because the engine's subprocess keeps its compiled modules in it."""
    folder = tmp_path_factory.mktemp("environments")
    # Matplotlib lists the fonts of the system once, which takes macOS 15 seconds. The list outlives the run.
    (folder / "matplotlib").symlink_to(pytestconfig.cache.mkdir("matplotlib"))
    return folder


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
    from datenstrecke.connections.services.connections import connection_set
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
    repositories.commit_write(
        project.folder, "main", {"flows/main.yaml": FLOW}, "Add a flow", "Olga", "owner@example.com"
    )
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
    from datenstrecke.integrations import runtime
    from datenstrecke.runs.runtime import main

    def process_wait(
        command: list[str],
        folder: Path,
        environment: dict[str, str],
        beat: object,
        output: Callable[[str], None],
        **_: Any,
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
    from datenstrecke.flows.services import tasks
    from datenstrecke.integrations import environments, runtime, temporal
    from datenstrecke.runs.services import nodes, remote_sync, runs

    schedules: dict[str, dict[str, Any]] = {}
    monkeypatch.setattr(environments, "environment_ensure", lambda checkout, beat=None, **_: Path(sys.executable))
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

    def workflow_run(name: str, *args: Any, **options: Any) -> Any:
        if name == "remote_sync":
            return remote_sync.remote_sync(project_id=args[0], again=args[1])
        return tasks.task_execute(request=args[0], beat=lambda: None)

    monkeypatch.setattr(temporal, "workflow_run", workflow_run)
    monkeypatch.setattr(temporal, "workflow_wait", lambda id, **options: None)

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
def client_of() -> "Callable[[User], APIClient]":
    from rest_framework.test import APIClient

    def make(user: "User") -> APIClient:
        client = APIClient()
        client.force_login(user)
        return client

    return make


@pytest.fixture
def folder(tmp_path: Path) -> Folder:
    """Two small files to read and no flow."""
    folder = Folder(tmp_path / "shop")
    folder.write("datenstrecke.yaml", MANIFEST)
    folder.write("connections.yaml", "files: {type: local, root: data}\n")
    (folder.root / "data").mkdir()
    pl.DataFrame({"id": [1, 2, 3, 4], "kind": ["a", "b", "a", None], "amount": [10.0, 20.0, 30.0, 40.0]}).write_parquet(
        folder.root / "data" / "orders.parquet"
    )
    pl.DataFrame({"kind": ["a", "b"], "label": ["Apple", "Bread"]}).write_csv(folder.root / "data" / "kinds.csv")
    return folder


@pytest.fixture(scope="session")
def built_example(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The golden project, built once with fewer customers. Tests must not change it."""
    root = tmp_path_factory.mktemp("golden") / "churn"
    shutil.copytree(EXAMPLES / "churn", root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    churn_seed(root / "data" / "lake", customers=1_500)
    folder = Folder(root)
    folder.statuses = folder.build()  # type: ignore[attr-defined]
    return folder


@pytest.fixture(scope="session")
def built_bikeshare(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The example with every feature, built for prod once with less data. Tests must not change it."""
    root = tmp_path_factory.mktemp("every") / "bikeshare"
    shutil.copytree(EXAMPLES / "bikeshare", root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    bikeshare_seed(root / "data", root / "data", days=240, bikes=200, last=date(2026, 12, 25))
    folder = Folder(root)
    folder.statuses = folder.build(env="prod")  # type: ignore[attr-defined]
    folder.approved = folder.build(env="prod", approved=frozenset({"work_orders"}))  # type: ignore[attr-defined]
    return folder


@pytest.fixture(scope="session")
def built_bakery(tmp_path_factory: pytest.TempPathFactory) -> Folder:
    """The example that forecasts, built once with fewer shops. Tests must not change it."""
    root = tmp_path_factory.mktemp("forecasting") / "bakery"
    shutil.copytree(EXAMPLES / "bakery", root, ignore=shutil.ignore_patterns("data", ".datenstrecke", ".venv"))
    bakery_seed(root / "data", root / "data", shops=3, last=date(2026, 12, 25))
    folder = Folder(root)
    folder.statuses = folder.build()  # type: ignore[attr-defined]
    return folder


@pytest.fixture
def example(built_example: Folder, tmp_path: Path) -> Folder:
    """A private copy of the built golden project."""
    shutil.copytree(built_example.root, tmp_path / "churn")
    return Folder(tmp_path / "churn")


@pytest.fixture(scope="session")
def mlflow_empty(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The folder of an MLflow without runs. To create its database takes half a second, and to copy it nothing."""
    folder = tmp_path_factory.mktemp("mlflow")
    Tracker.local(folder).connect().search_experiments()
    return folder


@pytest.fixture
def lab(folder: Folder, mlflow_empty: Path) -> Folder:
    shutil.copytree(mlflow_empty, folder.local().state / "mlflow")
    rows = 400
    pl.DataFrame(
        {
            "x": [float(i % 40) for i in range(rows)],
            "g": [("a", "b", "c")[i % 3] for i in range(rows)],
            "ok": [(i % 40) > 20 for i in range(rows)],
            "level": [("low", "mid", "high")[min((i % 40) // 14, 2)] for i in range(rows)],
            "y": [2.0 * (i % 40) + (i % 3) for i in range(rows)],
        }
    ).write_parquet(folder.root / "data/lab.parquet")
    return folder
