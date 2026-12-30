"""Starts `datenstrecke.runs.runtime` in the environment of a project. Nothing else runs project code."""

import fcntl
import hashlib
import json
import os
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

import structlog
from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.uv import problem_of
from datenstrecke.runs.payload import PAYLOAD, secrets_write

logger = structlog.get_logger(__name__)

READY = ".ready"
"""Marks an environment that is complete. Its time says when somebody needed the environment last."""


class InfrastructureError(Exception):
    """The process, the disk or the network failed. Temporal tries again."""


def nothing(*_: Any) -> None:
    return None


@contextmanager
def file_lock(path: Path, beat: Callable[[], None], *, shared: bool = False) -> Generator[None]:
    """One process at a time, or many that share it. The others wait, and say that they are alive."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as file:
        while True:
            try:
                fcntl.flock(file, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                beat()
                time.sleep(0.5)
        yield


UV_NEEDS = {"PATH", "HOME", "LANG", "TMPDIR", "SSL_CERT_FILE", "SSL_CERT_DIR"}
UV_PROXIES = {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}


def uv_environment(folder: Path) -> dict[str, str]:
    """What uv sees: its own settings and the way to the network. `folder` is where it installs a project.

    Building a package runs code of that package with the same variables, so nothing else of the server is passed on.
    """
    given = {
        name: value
        for name, value in os.environ.items()
        if name in UV_NEEDS or name.upper() in UV_PROXIES or name.startswith("UV_")
    }
    return {**given, "UV_PROJECT_ENVIRONMENT": str(folder)}


def environment_name(lock: bytes) -> str:
    """Environments are cached by the hash of the lockfile."""
    return hashlib.blake2b(lock, digest_size=8).hexdigest()


def environment_use(folder: Path) -> bool:
    """Whether an environment is complete. What is needed now is not old, so nobody deletes it soon."""
    try:
        os.utime(folder / READY)
    except FileNotFoundError:
        return False
    return True


def environment_ensure(
    checkout: Path, beat: Callable[[], None] = nothing, output: Callable[[str], None] = nothing
) -> Path:
    """The Python of the project's environment, which is installed first if it is not there."""
    lock = checkout / "uv.lock"
    if not lock.exists():
        raise ApplicationError(_("The project has no uv.lock. Lock its dependencies first"), code="no_lock")
    folder = settings.ENVIRONMENTS_DIR / environment_name(lock.read_bytes())
    if not environment_use(folder):
        with file_lock(folder.with_suffix(".lock"), beat):
            if not environment_use(folder):
                # The engine comes from the server, and everything it needs from the lockfile.
                command = ["uv", "sync", "--frozen", "--no-dev", "--no-install-package", "datenstrecke"]
                code, printed = process_wait(command, checkout, uv_environment(folder), beat, output)
                if code:
                    reason = problem_of(printed)
                    raise ApplicationError(
                        _("The Python environment cannot be installed: {reason}"),
                        code="environment",
                        values={"reason": reason},
                    )
                (folder / READY).touch()
    return folder / "bin" / "python"


@contextmanager
def environment_open(checkout: Path, beat: Callable[[], None] = nothing) -> Generator[Path]:
    """The Python of the project's environment, for as long as a process uses it. Nobody deletes it meanwhile."""
    while True:
        python = environment_ensure(checkout, beat)
        folder = settings.ENVIRONMENTS_DIR / environment_name((checkout / "uv.lock").read_bytes())
        with file_lock(folder.with_suffix(".lock"), beat, shared=True):
            # It may have been deleted just before.
            if python.exists():
                yield python
                return


def last_line(text: str) -> str:
    """Where a program says what went wrong."""
    return text.strip().rsplit("\n", 1)[-1]


def process_kill(process: subprocess.Popen) -> None:
    """The process and everything it started."""
    for sign in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sign)
        except ProcessLookupError:
            return
        try:
            process.wait(5)
            return
        except subprocess.TimeoutExpired:
            continue


def process_wait(
    command: list[str],
    folder: Path,
    environment: dict[str, str],
    beat: Callable[[], None],
    output: Callable[[str], None],
) -> tuple[int, str]:
    """Run a process to its end. `beat` may raise, which kills the process."""
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(
            command, cwd=folder, env=environment, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
        read, last = 0, time.monotonic()

        def flush() -> None:
            nonlocal read
            size = os.fstat(log.fileno()).st_size
            if size > read:
                output(os.pread(log.fileno(), size - read, read).decode(errors="replace"))
                read = size

        try:
            while process.poll() is None:
                time.sleep(0.1)
                if time.monotonic() - last > 2:
                    beat()
                    flush()
                    last = time.monotonic()
        except BaseException:
            process_kill(process)
            raise
        finally:
            flush()
        return process.returncode, os.pread(log.fileno(), 100_000, max(read - 100_000, 0)).decode(errors="replace")


def process_environment(home: str, secrets: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """What project code sees. Nothing of the server's own environment is passed on.

    `secrets` are those of each connection, by field.
    """
    # A folder that holds only the datenstrecke package, so that a project never imports the server's settings.
    package = settings.ENVIRONMENTS_DIR / "package"
    package.mkdir(parents=True, exist_ok=True)
    with suppress(FileExistsError):
        (package / "datenstrecke").symlink_to(settings.PACKAGE_DIR / "datenstrecke")
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": home,
        "TMPDIR": home,
        "LANG": "C.UTF-8",
        "PYTHONPATH": str(package),
        "PYTHONUNBUFFERED": "1",
        # Without this every task compiles scikit-learn again, which takes seconds.
        "PYTHONPYCACHEPREFIX": str(settings.ENVIRONMENTS_DIR / "bytecode"),
        "MPLBACKEND": "agg",
        # MLflow draws plots of an evaluation. Without this it looks for the fonts of the system each time, for half
        # a minute.
        "MPLCONFIGDIR": str(settings.ENVIRONMENTS_DIR / "matplotlib"),
        # A wrong address should fail in seconds, not after the minutes that MLflow waits by default.
        "MLFLOW_HTTP_REQUEST_MAX_RETRIES": "3",
        # Off, unless the operator has said otherwise.
        "MLFLOW_DISABLE_TELEMETRY": os.environ.get("MLFLOW_DISABLE_TELEMETRY", "true"),
        **secrets_write(secrets),
    }


def runtime_run(
    *,
    checkout: Path,
    payload: dict[str, Any],
    secrets: Mapping[str, Mapping[str, str]],
    beat: Callable[[], None] = nothing,
    output: Callable[[str], None] = nothing,
) -> dict[str, Any]:
    """Run one task and return its answer. An error in the project is an ApplicationError."""
    with environment_open(checkout, beat) as python, tempfile.TemporaryDirectory(prefix="datenstrecke-") as home:
        result, file = Path(home) / "result.json", Path(home) / "payload.json"
        file.write_text(json.dumps({**payload, "checkout": str(checkout), "result": str(result)}, default=str))
        environment = {**process_environment(home, secrets), PAYLOAD: str(file)}
        command = [str(python), "-m", "datenstrecke.runs.runtime", str(file)]
        code, tail = process_wait(command, checkout, environment, beat, output)
        if not result.exists():
            reason = "ran out of memory or was killed" if code in (-9, 137) else f"ended with code {code}"
            raise InfrastructureError(f"The process {reason}. {last_line(tail)}".strip())
        answer = json.loads(result.read_text())
    if not answer["ok"]:
        if answer["retryable"]:
            raise InfrastructureError(answer["error"])
        raise ApplicationError(answer["error"], code="project_error")
    return answer["value"]
