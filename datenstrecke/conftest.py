"""Fixtures for the tests of the server and of the MCP server. Those of the engine do not touch them."""

import io
import json
import os
import sys
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import chdir, redirect_stdout
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from uuid import UUID

# The pytest workers share the processor. With a thread per core in each of them, they wait for each other.
os.environ.update(POLARS_MAX_THREADS="1", OMP_NUM_THREADS="1")
FOLDER = Path(tempfile.mkdtemp(prefix="datenstrecke-test-"))
os.environ.update(
    DATENSTRECKE_DEBUG="false",
    DATENSTRECKE_SECRET_KEY="test",
    DATENSTRECKE_ENCRYPTION_KEYS="test",
    DATENSTRECKE_SECURE_COOKIES="false",
    DATENSTRECKE_PASSWORD_SIGN_IN="true",
    DATENSTRECKE_STORE=str(FOLDER / "store"),
    DATENSTRECKE_REPOS=str(FOLDER / "repos"),
    DATENSTRECKE_DATA=str(FOLDER / "data"),
    DATENSTRECKE_ENVIRONMENTS=str(FOLDER / "environments"),
)
for name in ("DATENSTRECKE_HOST", "DATENSTRECKE_ADMIN_EMAIL", "DATENSTRECKE_ADMIN_PASSWORD"):
    os.environ.pop(name, None)

import pytest  # noqa: E402  # after the environment, which the settings read

if TYPE_CHECKING:
    import httpx
    from litestar import Litestar

    from datenstrecke.server.db import models as m
    from datenstrecke.server.db.session import Session
    from datenstrecke.server.settings import Settings
    from datenstrecke.server.tests.factories import Make


@pytest.fixture(scope="session")
def anyio_backend() -> tuple[str, dict[str, Any]]:
    """One event loop for all tests of a worker, because the connections to Postgres belong to one."""
    return "asyncio", {"use_uvloop": True}


@pytest.fixture(scope="session", autouse=True)
def without_env_file() -> None:
    """Whatever the `.env` of the checkout says."""
    try:
        from datenstrecke.server.settings import BaseGroup
    except ImportError:
        return
    for group in (BaseGroup, *BaseGroup.__subclasses__()):
        for settings in (group, *group.__subclasses__()):
            settings.model_config["env_file"] = None


@pytest.fixture(scope="session")
def postgres() -> Iterator[str]:
    """A Postgres in memory for each pytest worker, started by the first test that needs a database."""
    from testcontainers.community.postgres import PostgresContainer

    container = PostgresContainer("postgres:18").with_command("-c fsync=off").with_tmpfs_mount("/var/lib/postgresql")
    with container as server:
        yield server.get_connection_url(driver=None)


@pytest.fixture(scope="session")
async def database(postgres: str) -> AsyncIterator[None]:
    """The tables as the migrations make them, with the preset roles, which are the same for every test."""
    from anyio.to_thread import run_sync

    from datenstrecke.server import config
    from datenstrecke.server.domain.access.services.roles import RoleService
    from datenstrecke.server.tests.database import migrate

    config.alchemy.connection_string = postgres.replace("postgresql://", "postgresql+asyncpg://")
    await run_sync(migrate, config.alchemy)
    async with config.alchemy.open() as session:
        await RoleService(session).setup()
        await session.commit()
    yield
    await config.alchemy.engine.dispose()


@pytest.fixture
async def db_session(database: None) -> "AsyncIterator[Session]":
    """A session of the test. What the server does has sessions of its own, so it sees only what is committed."""
    from datenstrecke.server import config
    from datenstrecke.server.tests.database import empty

    async with config.alchemy.open() as session:
        yield session
    async with config.alchemy.open() as session:
        await empty(session)


@pytest.fixture
def make(db_session: "Session") -> "Make":
    from datenstrecke.server.tests.factories import Make

    return Make(db_session)


@pytest.fixture
def settings() -> "Iterator[Settings]":
    """The settings of the server. A change lasts for one test."""
    from datenstrecke.server.settings import settings_get

    found = settings_get()
    before = [(group, dict(vars(group))) for group in vars(found).values()]
    yield found
    for group, values in before:
        vars(group).update(values)


@pytest.fixture
async def owner(make: "Make") -> "m.User":
    from datenstrecke.server.domain.access.services.bindings import RoleBindingService

    user = await make.user(email="owner@example.com", first_name="Olga")
    await RoleBindingService(make.session).make_administrator(user)
    await make.session.commit()
    return user


@pytest.fixture
def providers(settings: "Settings") -> None:
    """Every provider is configured: the one of the company, Google, GitLab and GitHub."""
    settings.oidc.server_url = "https://login.test"
    for provider in (settings.oidc, settings.google, settings.gitlab, settings.github):
        provider.client_id, provider.client_secret = "x", "y"


@pytest.fixture(scope="session")
def environments(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One folder for all tests of a worker, because the engine's subprocess keeps its compiled modules in it."""
    return tmp_path_factory.mktemp("environments")


@pytest.fixture
def server(settings: "Settings", tmp_path: Path, environments: Path) -> Path:
    """Folders of their own for one test."""
    settings.server.store = str(tmp_path / "store")
    settings.server.repos = tmp_path / "repos"
    settings.server.data = tmp_path / "data"
    settings.server.environments = environments
    settings.mlflow.tracking_uri = f"sqlite:///{tmp_path / 'mlflow.db'}"
    return tmp_path


@pytest.fixture
async def shop(server: Path, owner: "m.User", db_session: "Session") -> "m.Project":
    """A project that reads a file, sums it up and writes the sums to a file, with a branch called `work`."""
    import polars as pl

    from datenstrecke.server.domain.connections.services.connections import ConnectionService
    from datenstrecke.server.domain.projects.schemas import ProjectInput
    from datenstrecke.server.domain.projects.services.branches import BranchService
    from datenstrecke.server.domain.projects.services.projects import ProjectService
    from datenstrecke.server.integrations import repositories

    project = await ProjectService(db_session).make(ProjectInput(slug="shop"), actor=owner)
    folder = project.data_folder / "files"
    folder.mkdir(parents=True)
    pl.DataFrame({"id": [1, 2, 3], "kind": ["a", "b", "a"], "amount": [1.0, 2.0, 3.0]}).write_parquet(
        folder / "orders.parquet"
    )
    bindings = {"prod": {"type": "local", "root": "files"}, "dev": {"type": "local", "root": "files"}}
    await ConnectionService(db_session).define(project, name="files", description="", bindings=bindings)
    repositories.commit_write("shop", "main", {"flows/main.yaml": FLOW}, "Add a flow", "Olga", "owner@example.com")
    await BranchService(db_session).make(project, "work")
    await db_session.commit()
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


class EngineHere:
    """The engine in this process, because one of its own takes half a second to start."""

    ahead: list[str] = []

    def __init__(self, environment: dict[str, str]) -> None:
        self.folder, self.environment = tempfile.TemporaryDirectory(), environment
        self.home = Path(self.folder.name)

    async def run(self, payload: Path, checkout: Path, secrets: dict[str, str], output: Any) -> tuple[int, str]:
        from datenstrecke.engine.runtime import main

        printed, environment = io.StringIO(), {**self.environment, "HOME": str(self.home), **secrets}
        with patch.dict(os.environ, environment, clear=True), chdir(checkout), redirect_stdout(printed):
            main(str(payload))
        await output(printed.getvalue())
        return 0, printed.getvalue()

    def modules(self) -> list[str]:
        return []

    async def close(self) -> None:
        self.folder.cleanup()


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """The engine runs in this process.

    `runs/tests/test_process.py` replaces this fixture and starts the process, as a worker does.
    """
    from datenstrecke.server.integrations import engines

    async def engine_start(python: Path, environment: dict[str, str], modules: list[str]) -> EngineHere:
        return EngineHere(environment)

    monkeypatch.setattr(engines, "engine_start", engine_start)


class Inline:
    """What the workflow of a build does, one step after the other, and the schedules that Temporal would keep."""

    def __init__(self) -> None:
        self.schedules: dict[str, dict[str, Any]] = {}

    async def __call__(self, run_id: str | UUID) -> str:
        from datenstrecke.server.domain.runs import activities

        run_id, outcomes = str(run_id), dict[str, str]()
        # Outside of a worker there is nobody to send heartbeats to.
        for step in await activities.run_plan(run_id):
            good = all(outcomes[need] == "good" for need in step.needs)
            outcomes[step.node] = await activities.node_execute(run_id, step.node) if good else "skipped"
        if "waiting" in outcomes.values():
            return "waiting"
        return await activities.run_finish(run_id, False)


@pytest.fixture
def inline(monkeypatch: pytest.MonkeyPatch, server: Path, engine: None) -> Inline:
    """Temporal replaced by plain calls."""
    from datenstrecke.server.domain.flows import activities, tasks
    from datenstrecke.server.integrations import runtime, temporal

    found = Inline()

    async def environment_ensure(checkout: Path) -> Path:
        return Path(sys.executable)

    async def pool_workers(pool: str) -> list[dict[str, Any]]:
        return [{"identity": "test", "seen_at": ""}]

    async def schedule_set(id: str, **values: Any) -> None:
        found.schedules[id] = values

    async def schedule_delete(id: str) -> None:
        del found.schedules[id]

    async def schedule_list(prefix: str) -> dict[str, None]:
        return dict.fromkeys(found.schedules)

    async def nothing(*args: Any, **options: Any) -> None:
        return None

    async def workflow_run(name: str, request: dict[str, Any], **options: Any) -> Any:
        # Temporal carries both as JSON.
        return json.loads(json.dumps(await activities.task_execute(json.loads(json.dumps(request)))))

    # The process gets nothing of this environment, so coverage has to be told to measure it as well.
    environment = runtime.process_environment
    coverage = {name: value for name, value in os.environ.items() if name == "COVERAGE_PROCESS_CONFIG"}
    monkeypatch.setattr(runtime, "process_environment", lambda *args: {**environment(*args), **coverage})
    monkeypatch.setattr(runtime, "environment_ensure", environment_ensure)
    monkeypatch.setattr(tasks, "SEEN", {})
    for replacement in (pool_workers, schedule_set, schedule_delete, schedule_list, workflow_run):
        monkeypatch.setattr(temporal, replacement.__name__, replacement)
    monkeypatch.setattr(temporal, "workflow_start", nothing)
    monkeypatch.setattr(temporal, "workflow_signal", nothing)
    monkeypatch.setattr("temporalio.activity.heartbeat", lambda *details: None)
    return found


@pytest.fixture(scope="session")
def app(without_env_file: None) -> "Litestar":
    from datenstrecke.server.asgi import create_app

    return create_app()


@pytest.fixture
async def browser(app: "Litestar", db_session: "Session") -> "AsyncIterator[Callable[[], httpx.AsyncClient]]":
    """Makes browsers. Each one keeps its own cookies, and sends the token against forged requests with them."""
    from datenstrecke.server.tests.client import client_make

    opened: list[httpx.AsyncClient] = []

    def open() -> "httpx.AsyncClient":
        opened.append(client_make(app))
        return opened[-1]

    app.stores.get("throttle")._store.clear()  # type: ignore[attr-defined]  # the attempts of other tests
    yield open
    for client in opened:
        await client.aclose()


@pytest.fixture
def client_of(browser: "Callable[[], httpx.AsyncClient]", db_session: "Session") -> Callable[..., Any]:
    """The browser of somebody who is signed in: `await client_of(user)`."""
    from datenstrecke.server.domain.accounts.authentication import COOKIE
    from datenstrecke.server.domain.accounts.services.sessions import BrowserSessionService

    async def sign_in(user: "m.User") -> "httpx.AsyncClient":
        client = browser()
        client.cookies.set(COOKIE, await BrowserSessionService(db_session).start(user))
        await db_session.commit()
        return client

    return sign_in
