"""The worker's side of a session: a marimo server that runs until it is idle or stopped."""

import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import httpx
import structlog
from django.conf import settings
from django.utils import timezone

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.core.relay import port_open
from datenstrecke.integrations.environments import environment_open
from datenstrecke.integrations.gateway import gateway_open
from datenstrecke.integrations.processes import last_line, limits_check, process_open
from datenstrecke.integrations.runtime import Tenancy, process_environment, project_room
from datenstrecke.integrations.sandbox import sandbox_active
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services.keeping import notebook_keep
from datenstrecke.notebooks.services.sessions import notebook_session_end
from datenstrecke.organizations.models import UsageRecord
from datenstrecke.organizations.services.usage import usage_timed
from datenstrecke.projects import repositories
from datenstrecke.projects.selectors.projects import environment_commit
from datenstrecke.runs.payload import PAYLOAD
from datenstrecke.runs.selectors.payloads import payload_get, tenancy_get

logger = structlog.get_logger(__name__)


def server_answers(url: str) -> bool:
    try:
        httpx.get(url, timeout=2)
    except httpx.TransportError:
        return False
    return True


def notebook_serve(*, session_id: str, beat: Callable[[], None]) -> str:
    """Run a marimo edit server until it is idle or stopped, then commit what changed."""
    session = NotebookSession.objects.select_related("project", "owner").get(id=session_id)
    project = session.project
    folder = settings.ENVIRONMENTS_DIR / "sessions" / str(session.id)
    with ExitStack() as held:
        try:
            commit = environment_commit(project=project, environment=session.environment)
            checkout = repositories.checkout(project.folder, commit)
            tenancy = tenancy_get(project=project)
            # The time limit is the one of a step. A session goes on for as long as somebody works in it.
            tenancy = replace(tenancy, limits=replace(tenancy.limits, seconds=0))
            python = held.enter_context(environment_open(checkout, beat, space=tenancy.space))
            shutil.copytree(checkout, folder, dirs_exist_ok=True, symlinks=True)
        except ApplicationError as error:
            notebook_session_end(session=session, status=NotebookSession.Status.FAILED, error=error.message)
            return "failed"
        with usage_timed(project=project, kind=UsageRecord.Kind.NOTEBOOK, detail=session.path):
            return notebook_run(
                session=session, python=python, folder=folder, commit=commit, tenancy=tenancy, beat=beat
            )


def marimo_configure(*, home: Path, theme: str) -> None:
    """Write the settings of the user, which marimo reads first, so that those of the project win."""
    file = home / ".config" / "marimo" / "marimo.toml"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f'[display]\ntheme = "{theme}"\n')


def notebook_run(
    *,
    session: NotebookSession,
    python: Path,
    folder: Path,
    commit: str,
    tenancy: Tenancy,
    beat: Callable[[], None],
) -> str:
    """Serve the files of a session, and keep what changed once the server has ended."""
    project, home = session.project, folder / ".home"
    home.mkdir(exist_ok=True)
    marimo_configure(home=home, theme=session.theme)
    payload, _ = payload_get(
        project=project, environment=session.environment, commit=commit, task="session", checkout=str(folder), result=""
    )
    # A session reads snapshots, not connections. Their addresses are left out as well.
    payload["connections"] = {}
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    # A connection from this machine comes to the address of the jail, and not to its loopback.
    host = "0.0.0.0" if sandbox_active() else "127.0.0.1"
    environment = {**process_environment(str(home), {}, tenancy.space), PAYLOAD: str(home / "payload.json")}
    command = [
        str(python), "-m", "marimo", "edit", session.path, "--headless", "--host", host, "--port", str(port),
        "--base-url", f"/notebooks/{session.id}", "--no-token", "--timeout", "30", "--skip-update-check",
        "--allow-origins", session.origin or "*",
    ]  # fmt: skip
    room = project_room(payload, python=python, home=folder, tenancy=tenancy, port=port)
    stopped = ""
    try:
        with (
            gateway_open(home, workspace=project.folder) as tracking,
            (home / "marimo.log").open("wb") as log,
        ):
            (home / "payload.json").write_text(json.dumps({**payload, "tracking_uri": tracking}, default=str))
            with (
                process_open(command, folder=folder, environment=environment, log=log, room=room) as process,
                port_open(port) as public,
            ):
                return notebook_watch(
                    session=session, process=process, ports=(port, public), home=home, tenancy=tenancy, beat=beat
                )
    except ApplicationError as error:
        stopped = error.message
        return "stopped"
    finally:
        notebook_keep(session=session, folder=folder, commit=commit)
        if stopped:
            model_update(instance=session, fields=["error"], data={"error": stopped[:500]})
        shutil.rmtree(folder, ignore_errors=True)


def notebook_watch(
    *,
    session: NotebookSession,
    process: subprocess.Popen,
    ports: tuple[int, int],
    home: Path,
    tenancy: Tenancy,
    beat: Callable[[], None],
) -> str:
    """Wait until the server of a session answers, and then until it ends. It has a port on this machine, and one that
    the proxy reaches."""
    port, public = ports
    local = f"http://127.0.0.1:{port}/notebooks/{session.id}/"
    deadline = time.monotonic() + 60
    while not server_answers(local):
        beat()
        if process.poll() is not None or time.monotonic() > deadline:
            last = last_line((home / "marimo.log").read_text(errors="replace"))
            reason = last or "marimo did not start"
            notebook_session_end(session=session, status=NotebookSession.Status.FAILED, error=reason)
            return "failed"
        time.sleep(0.5)
    # The address of this worker inside the compose network.
    host = os.environ.get("DATENSTRECKE_WORKER_HOST") or socket.gethostname()
    data = {"status": NotebookSession.Status.RUNNING, "address": f"{host}:{public}"}
    model_update(instance=session, fields=["status", "address"], data=data)
    logger.info(
        "notebook session started", session=str(session.id), project=session.project.slug, address=session.address
    )
    while process.poll() is None:
        beat()
        limits_check(process, tenancy.limits, 0)
        NotebookSession.objects.filter(id=session.id).update(seen_at=timezone.now())
        time.sleep(2)
    return "stopped"
