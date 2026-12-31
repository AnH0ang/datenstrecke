import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path

import httpx
import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.integrations.runtime import environment_open, last_line, process_environment, process_kill
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project, branch_of
from datenstrecke.projects.selectors.projects import environment_commit
from datenstrecke.projects.services.commits import FileWrite, commit_create, path_check
from datenstrecke.runs.payload import PAYLOAD
from datenstrecke.runs.selectors.payloads import payload_get
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)

EMPTY = """import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    import datenstrecke as ds

    return ds, mo


@app.cell
def _({arguments}):
    {body}
    return


if __name__ == "__main__":
    app.run()
"""


def notebook_create(*, project: Project, branch: str, name: str, dataset: str, actor: User) -> str:
    """A new notebook, empty or with a dataset already loaded."""
    path = path_check(f"notebooks/{name.removesuffix('.py')}.py")
    body = f'ds.dataset("{dataset}").collect()' if dataset else f'mo.md("# {name}")'
    text = EMPTY.format(arguments="ds" if dataset else "mo", body=body)
    files = [FileWrite(path=path, content=text)]
    commit_create(project=project, branch=branch, message=f"Add the notebook {name}", files=files, actor=actor)
    return path


@transaction.atomic
def notebook_session_start(
    *, project: Project, environment: str, path: str, actor: User, theme: str = NotebookSession.Theme.SYSTEM
) -> NotebookSession:
    repositories.file_read(project.slug, branch_of(environment), path)
    maker = actor.token_maker
    running = NotebookSession.objects.filter(
        project=project,
        environment=environment,
        path=path,
        owner=actor,
        token_maker=maker,
        status__in=NotebookSession.ACTIVE,
    ).first()
    if running:
        return running
    session = NotebookSession(
        project=project, environment=environment, path=path, owner=actor, token_maker=maker, theme=theme
    )
    session.full_clean()
    session.save()
    transaction.on_commit(lambda: notebook_session_launch(session=session))
    return session


def notebook_session_launch(*, session: NotebookSession) -> None:
    try:
        temporal.workflow_start("notebook", str(session.id), id=f"notebook:{session.id}", pool=temporal.INTERACTIVE)
    except ApplicationError as error:
        # Without this the session counts as active for ever, and nobody can start another one.
        notebook_session_end(session=session, status=NotebookSession.Status.FAILED, error=error.message)
        raise


def notebook_session_stop(*, session: NotebookSession) -> NotebookSession:
    if session.status not in NotebookSession.ACTIVE:
        raise ApplicationError(_("The session has already stopped"), code="session_ended")
    temporal.workflow_cancel(f"notebook:{session.id}")
    return session


def server_answers(url: str) -> bool:
    try:
        httpx.get(url, timeout=2)
    except httpx.TransportError:
        return False
    return True


def notebook_session_end(*, session: NotebookSession, status: str, error: str = "", commit: str = "") -> None:
    data = {"status": status, "error": error[:500], "commit": commit, "ended_at": timezone.now(), "address": ""}
    model_update(instance=session, fields=[*data], data=data)
    log = logger.bind(session=str(session.id), project=session.project.slug, status=status)
    if error:
        log.warning("notebook session ended", error=session.error)
    else:
        log.info("notebook session ended")


def notebook_serve(*, session_id: str, beat: Callable[[], None]) -> str:
    """Run a marimo edit server until it is idle or stopped, then commit what changed."""
    session = NotebookSession.objects.select_related("project", "owner").get(id=session_id)
    project = session.project
    folder = settings.ENVIRONMENTS_DIR / "sessions" / str(session.id)
    with ExitStack() as held:
        try:
            commit = environment_commit(project=project, environment=session.environment)
            checkout = repositories.checkout(project.slug, commit)
            python = held.enter_context(environment_open(checkout, beat))
            shutil.copytree(checkout, folder, dirs_exist_ok=True)
        except ApplicationError as error:
            notebook_session_end(session=session, status=NotebookSession.Status.FAILED, error=error.message)
            return "failed"
        return notebook_run(session=session, python=python, folder=folder, commit=commit, beat=beat)


def marimo_configure(*, home: Path, theme: str) -> None:
    """Write the settings of the user, which marimo reads first, so that those of the project win."""
    file = home / ".config" / "marimo" / "marimo.toml"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f'[display]\ntheme = "{theme}"\n')


def notebook_run(*, session: NotebookSession, python: Path, folder: Path, commit: str, beat: Callable[[], None]) -> str:
    """Serve the files of a session, and keep what changed once the server has ended."""
    project, home = session.project, folder / ".home"
    home.mkdir(exist_ok=True)
    marimo_configure(home=home, theme=session.theme)
    payload, _ = payload_get(
        project=project, environment=session.environment, commit=commit, task="session", checkout=str(folder), result=""
    )
    # A session reads snapshots, not connections. Their addresses are left out as well.
    payload["connections"] = {}
    (home / "payload.json").write_text(json.dumps(payload, default=str))
    with socket.socket() as probe:
        probe.bind(("", 0))
        port = probe.getsockname()[1]
    environment = {**process_environment(str(home), {}), PAYLOAD: str(home / "payload.json")}
    command = [
        str(python), "-m", "marimo", "edit", session.path, "--headless", "--host", "0.0.0.0", "--port", str(port),
        "--base-url", f"/notebooks/{session.id}", "--no-token", "--timeout", "30", "--skip-update-check",
    ]  # fmt: skip
    with (home / "marimo.log").open("wb") as log:
        process = subprocess.Popen(
            command, cwd=folder, env=environment, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
        try:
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
            data = {"status": NotebookSession.Status.RUNNING, "address": f"{host}:{port}"}
            model_update(instance=session, fields=["status", "address"], data=data)
            logger.info(
                "notebook session started", session=str(session.id), project=project.slug, address=session.address
            )
            while process.poll() is None:
                beat()
                NotebookSession.objects.filter(id=session.id).update(seen_at=timezone.now())
                time.sleep(2)
        finally:
            process_kill(process)
            notebook_keep(session=session, folder=folder, commit=commit)
            shutil.rmtree(folder, ignore_errors=True)
    return "stopped"


def notebook_keep(*, session: NotebookSession, folder: Path, commit: str) -> None:
    """Commit the notebooks that a session changed, on top of whatever the branch holds by now."""
    session.refresh_from_db()
    if session.status not in NotebookSession.ACTIVE:
        return
    project, branch = session.project, branch_of(session.environment)
    before = repositories.files_read(project.slug, commit)
    changed = {}
    for file in (folder / "notebooks").rglob("*.py"):
        path = file.relative_to(folder).as_posix()
        text = file.read_text(errors="replace")
        if "__marimo__" not in path and before.get(path) != text:
            changed[path] = text
    allowed = branch != MAIN and scope_granted(
        user=session.owner, scope=Scope.CODE_WRITE, project=project.slug, environment=session.environment
    )
    if not changed or not allowed:
        reason = "The changes were not saved" if changed else ""
        notebook_session_end(session=session, status=NotebookSession.Status.STOPPED, error=reason)
        return
    hashes = {file.path: file.hash for file in repositories.file_list(project.slug, branch)}
    old = {file.path: file.hash for file in repositories.file_list(project.slug, commit)}
    files = []
    for path, text in changed.items():
        if hashes.get(path) != old.get(path) and path in hashes:
            current, _ = repositories.file_read(project.slug, branch, path)
            text, conflict = repositories.text_merge(project.slug, old.get(path), text, current, path)
            if conflict:
                path, text = path.replace(".py", f"_{str(session.id)[-6:]}.py"), changed[path]
        files.append(FileWrite(path=path, content=text, base_hash=hashes.get(path)))
    names = ", ".join(Path(file.path).stem for file in files)
    session.owner.token_maker = session.token_maker
    try:
        saved = commit_create(
            project=project,
            branch=branch,
            message=f"Edit {names} in a notebook session",
            files=files,
            actor=session.owner,
        )
        notebook_session_end(session=session, status=NotebookSession.Status.STOPPED, commit=saved.commit)
    except ApplicationError as error:
        reason = f"The changes were not saved: {error.message}"
        notebook_session_end(session=session, status=NotebookSession.Status.STOPPED, error=reason)
