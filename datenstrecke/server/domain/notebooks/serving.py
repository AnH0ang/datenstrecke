"""The worker's side of a notebook session: a marimo edit server, and what becomes of the edits."""

import asyncio
import json
import shutil
import socket
import time
from contextlib import suppress
from pathlib import Path
from uuid import UUID

import httpx
import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import update
from sqlalchemy.orm import joinedload

from datenstrecke.engine.payload import PAYLOAD
from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.access.principal import principal_of
from datenstrecke.server.domain.access.scopes import Scope
from datenstrecke.server.domain.notebooks.service import NotebookSessionService
from datenstrecke.server.domain.projects.definitions import environment_commit
from datenstrecke.server.domain.projects.schemas import FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create
from datenstrecke.server.domain.runs.payloads import payload_make
from datenstrecke.server.integrations import repositories
from datenstrecke.server.integrations.processes import last_line, process_kill, process_start
from datenstrecke.server.integrations.runtime import environment_ensure, process_environment
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.settings import settings_get

logger = structlog.get_logger(__name__)

PATIENCE = 60
"""Seconds until marimo has to answer."""


async def notebook_serve(db_session: Session, session_id: UUID) -> str:
    """Run a marimo edit server until it is idle or stopped, then commit what changed."""
    sessions = NotebookSessionService(db_session)
    session = await sessions.get_one(
        id=session_id, load=[joinedload(m.NotebookSession.project), joinedload(m.NotebookSession.owner)]
    )
    project, folder = session.project, settings_get().server.environments / "sessions" / str(session.id)
    await db_session.commit()
    try:
        commit = await environment_commit(project, session.environment)
        checkout = await sync_to_thread(repositories.checkout, project.slug, commit)
        python = await environment_ensure(checkout)
        await sync_to_thread(shutil.copytree, checkout, folder, dirs_exist_ok=True)
    except ApplicationError as error:
        await sessions.end(session, "failed", error=error.message)
        return "failed"
    home = folder / ".home"
    home.mkdir(exist_ok=True)
    payload, _ = await payload_make(
        db_session,
        project,
        environment=session.environment,
        commit=commit,
        task="session",
        checkout=str(folder),
        result="",
    )
    await db_session.commit()
    # A session reads snapshots, not connections. Their addresses are left out as well.
    payload["connections"] = {}
    (home / "payload.json").write_text(json.dumps(payload, default=str))
    port = port_find()
    environment = {**process_environment(str(home)), PAYLOAD: str(home / "payload.json")}
    command = [
        str(python), "-m", "marimo", "edit", session.path, "--headless", "--host", "0.0.0.0", "--port", str(port),
        "--base-url", f"/notebooks/{session.id}", "--no-token", "--timeout", "30", "--skip-update-check",
    ]  # fmt: skip
    with (home / "marimo.log").open("wb") as log:
        process = await process_start(command, folder, environment, log)
        try:
            if not await server_wait(process, f"http://127.0.0.1:{port}{session.url}"):
                reason = last_line((home / "marimo.log").read_text(errors="replace")) or "marimo did not start"
                await sessions.end(session, "failed", error=reason)
                return "failed"
            # The address of this worker inside the network of the containers.
            host = settings_get().server.worker_host or socket.gethostname()
            session.status, session.address = "running", f"{host}:{port}"
            await db_session.commit()
            logger.info(
                "notebook session started", session=str(session_id), project=project.slug, address=session.address
            )
            await attended(db_session, session, process)
        finally:
            # Also after a cancel, which is how a person stops a session.
            await asyncio.shield(close(db_session, session, process, folder, commit))
    return "stopped"


def port_find() -> int:
    with socket.socket() as probe:
        probe.bind(("", 0))
        return probe.getsockname()[1]


async def server_wait(process: asyncio.subprocess.Process, url: str) -> bool:
    """Whether a server answers before its patience ends."""
    deadline = time.monotonic() + PATIENCE
    async with httpx.AsyncClient(timeout=2) as http:
        while process.returncode is None and time.monotonic() < deadline:
            with suppress(httpx.TransportError):
                await http.get(url)
                return True
            await asyncio.sleep(0.2)
    return False


async def attended(db_session: Session, session: m.NotebookSession, process: asyncio.subprocess.Process) -> None:
    """Until the process ends, say that the session is still there."""
    while process.returncode is None:
        await db_session.execute(
            update(m.NotebookSession).where(m.NotebookSession.id == session.id).values(seen_at=now())
        )
        await db_session.commit()
        with suppress(TimeoutError):
            await asyncio.wait_for(asyncio.shield(process.wait()), 10)


async def close(
    db_session: Session,
    session: m.NotebookSession,
    process: asyncio.subprocess.Process,
    folder: Path,
    commit: str,
) -> None:
    await process_kill(process)
    # A cancel can have come in the middle of a query.
    await db_session.rollback()
    await notebook_keep(db_session, session, folder, commit)
    await sync_to_thread(shutil.rmtree, folder, ignore_errors=True)


async def notebook_keep(db_session: Session, session: m.NotebookSession, folder: Path, commit: str) -> None:
    """Commit the notebooks that a session changed, on top of whatever the branch holds by now."""
    sessions = NotebookSessionService(db_session)
    await db_session.refresh(session, ["status"])
    if session.status not in m.OPEN:
        return
    project, branch = session.project, m.branch_of(session.environment)
    changed = await sync_to_thread(notebooks_changed, project.slug, folder, commit)
    owner = await principal_of(db_session, session.owner)
    allowed = branch != m.MAIN and owner.holds(Scope.CODE_WRITE, project.slug, session.environment)
    if not changed or not allowed:
        await sessions.end(session, "stopped", error="The changes were not saved" if changed else "")
        return
    files = await sync_to_thread(notebooks_merge, project.slug, branch, commit, changed, str(session.id)[-6:])
    names = ", ".join(Path(file.path).stem for file in files)
    try:
        saved = await commit_create(
            project, branch=branch, message=f"Edit {names} in a notebook session", files=files, actor=session.owner
        )
        await sessions.end(session, "stopped", commit=saved.commit)
    except ApplicationError as error:
        await sessions.end(session, "stopped", error=f"The changes were not saved: {error.message}")


def notebooks_changed(slug: str, folder: Path, commit: str) -> dict[str, str]:
    """Path to the text of every notebook that is not as the session found it."""
    before = repositories.files_read(slug, commit)
    found = {}
    for file in (folder / "notebooks").rglob("*.py"):
        path, text = file.relative_to(folder).as_posix(), file.read_text(errors="replace")
        if "__marimo__" not in path and before.get(path) != text:
            found[path] = text
    return found


def notebooks_merge(slug: str, branch: str, commit: str, changed: dict[str, str], mark: str) -> list[FileWrite]:
    """The edits on top of the branch. One that does not fit any more goes into a file of its own."""
    hashes = {file.path: file.hash for file in repositories.file_list(slug, branch)}
    old = {file.path: file.hash for file in repositories.commit_files(slug, commit)}
    files = []
    for path, text in changed.items():
        if hashes.get(path) != old.get(path) and path in hashes:
            current, _ = repositories.file_read(slug, branch, path)
            text, conflict = repositories.text_merge(slug, old.get(path), text, current, path)
            if conflict:
                path, text = path.replace(".py", f"_{mark}.py"), changed[path]
        files.append(FileWrite(path=path, content=text, base_hash=hashes.get(path)))
    return files
