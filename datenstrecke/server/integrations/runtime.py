"""Runs the engine in the environment of a project. Nothing else runs project code."""

import asyncio
import fcntl
import hashlib
import json
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

import structlog

from datenstrecke.server.integrations.engines import RESERVE
from datenstrecke.server.integrations.processes import Output, last_line, nothing, process_wait
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.settings import ROOT, settings_get

logger = structlog.get_logger(__name__)


class InfrastructureError(Exception):
    """The process, the disk or the network failed. Temporal tries again."""


@asynccontextmanager
async def file_lock(path: Path) -> AsyncGenerator[None]:
    """One process at a time. The others wait."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as file:
        while True:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(0.5)
        yield


async def environment_ensure(checkout: Path) -> Path:
    """The Python of the project's environment. Environments are cached by the hash of the lockfile."""
    lock, environments = checkout / "uv.lock", settings_get().server.environments
    if not lock.exists():
        raise ApplicationError("The project has no uv.lock. Lock its dependencies first", code="no_lock")
    digest = hashlib.blake2b(lock.read_bytes(), digest_size=8).hexdigest()
    folder = environments / digest
    python, ready = folder / "bin" / "python", folder / ".ready"
    if ready.exists():
        return python
    async with file_lock(environments / f"{digest}.lock"):
        if not ready.exists():
            # The engine comes from the server, and everything it needs from the lockfile.
            command = ["uv", "sync", "--frozen", "--no-dev", "--no-install-package", "datenstrecke"]
            environment = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(folder)}
            environment.pop("VIRTUAL_ENV", None)
            code, output = await process_wait(command, checkout, environment)
            if code:
                last = last_line(output) or f"exit code {code}"
                raise ApplicationError(f"The Python environment cannot be installed: {last}", code="environment")
            ready.touch()
    return python


def process_environment(home: str = "") -> dict[str, str]:
    """What project code sees, next to the secrets of its connections. Nothing of the server's own is passed on."""
    environments = settings_get().server.environments
    # A folder that holds only the datenstrecke package, so that a project never imports what lies beside it.
    package = environments / "package"
    package.mkdir(parents=True, exist_ok=True)
    with suppress(FileExistsError):
        (package / "datenstrecke").symlink_to(ROOT / "datenstrecke")
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": home,
        "TMPDIR": home,
        "LANG": "C.UTF-8",
        "PYTHONPATH": str(package),
        "PYTHONUNBUFFERED": "1",
        # Without this every task compiles scikit-learn again, which takes seconds.
        "PYTHONPYCACHEPREFIX": str(environments / "bytecode"),
        "MPLBACKEND": "agg",
        # MLflow draws plots of an evaluation. Without this it looks for the fonts of the system each time, for half
        # a minute.
        "MPLCONFIGDIR": str(environments / "matplotlib"),
        # A wrong address should fail in seconds, not after the minutes that MLflow waits by default.
        "MLFLOW_HTTP_REQUEST_MAX_RETRIES": "3",
    }


async def runtime_run(
    *, checkout: Path, payload: dict[str, Any], secrets: dict[str, str], output: Output = nothing
) -> dict[str, Any]:
    """Run one task and return its answer. An error in the project is an ApplicationError."""
    python = await environment_ensure(checkout)
    async with RESERVE.engine(python, process_environment(), payload["task"]) as engine:
        result, file = engine.home / "result.json", engine.home / "payload.json"
        file.write_text(json.dumps({**payload, "checkout": str(checkout), "result": str(result)}, default=str))
        code, tail = await engine.run(file, checkout, secrets, output)
        if not result.exists():
            reason = "ran out of memory or was killed" if code in (-9, 137) else f"ended with code {code}"
            raise InfrastructureError(f"The process {reason}. {last_line(tail)}".strip())
        answer = json.loads(result.read_text())
    if not answer["ok"]:
        if answer["retryable"]:
            raise InfrastructureError(answer["error"])
        raise ApplicationError(answer["error"], code="project_error")
    return answer["value"]
