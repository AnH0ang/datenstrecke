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
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

import psutil
import structlog
from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.gateway import gateway_open
from datenstrecke.integrations.sandbox import Limits, Room, jailed, sandbox_active
from datenstrecke.integrations.uv import problem_of
from datenstrecke.runs.payload import PAYLOAD, secrets_write

logger = structlog.get_logger(__name__)

READY = ".ready"
"""Marks an environment that is complete. Its time says when somebody needed the environment last."""


ANSWER_SIZE = 100 * 1024**2


@dataclass(frozen=True)
class Tenancy:
    """Whose code runs: the organisation that it may share packages with, and how much that one may take."""

    space: str
    limits: Limits = field(default_factory=Limits)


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


UV_FILES = ("SSL_CERT_FILE", "SSL_CERT_DIR", "UV_CONFIG_FILE")
"""Settings that name a file, which a jail has to show."""


def space_folder(space: str) -> Path:
    """What the projects of one organisation share on a worker: installed packages and compiled modules."""
    return settings.ENVIRONMENTS_DIR / "spaces" / space


def uv_environment(folder: Path, space: str = "") -> dict[str, str]:
    """What uv sees: its own settings and the way to the network. `folder` is where it installs a project.

    Building a package runs code of that package with the same variables, so nothing else of the server is passed on.
    Such code can also write to the cache of uv, so each space has its own.
    """
    given = {
        name: value
        for name, value in os.environ.items()
        if name in UV_NEEDS or name.upper() in UV_PROXIES or name.startswith("UV_")
    }
    if space and sandbox_active():
        given["UV_CACHE_DIR"] = str(uv_cache(space))
    return {**given, "UV_PROJECT_ENVIRONMENT": str(folder)}


def uv_cache(space: str) -> Path:
    folder = space_folder(space) / "cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def uv_room(space: str, *, read: tuple[Path, ...] = (), write: tuple[Path, ...] = ()) -> Room:
    """Where uv runs, because building a package runs foreign code."""
    files = [Path(os.environ[name]) for name in UV_FILES if os.environ.get(name)]
    return Room(read=(*files, *read), write=(uv_cache(space), *write), links=True)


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


def environment_folder(lock: bytes, space: str) -> Path:
    """Where the environment of a lockfile is. The server installs those of its templates itself, for everybody.

    Any other one belongs to a space, because the packages in it may have been built from the files of a project.
    """
    name = environment_name(lock)
    common = settings.ENVIRONMENTS_DIR / name
    if not space or not sandbox_active() or environment_use(common):
        return common
    return space_folder(space) / name


def environment_ensure(
    checkout: Path,
    beat: Callable[[], None] = nothing,
    output: Callable[[str], None] = nothing,
    *,
    space: str = "",
) -> Path:
    """The Python of the project's environment, which is installed first if it is not there.

    Without a space, the server installs it for itself, and the files have to be its own.
    """
    lock = checkout / "uv.lock"
    if not lock.exists():
        raise ApplicationError(_("The project has no uv.lock. Lock its dependencies first"), code="no_lock")
    folder = environment_folder(lock.read_bytes(), space)
    if not environment_use(folder):
        with file_lock(folder.with_suffix(".lock"), beat):
            if not environment_use(folder):
                # The engine comes from the server, and everything it needs from the lockfile.
                command = ["uv", "sync", "--frozen", "--no-dev", "--no-install-package", "datenstrecke"]
                folder.mkdir(parents=True, exist_ok=True)
                room = uv_room(space, read=(checkout,), write=(folder,)) if space else None
                code, printed = process_wait(command, checkout, uv_environment(folder, space), beat, output, room=room)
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
def environment_open(checkout: Path, beat: Callable[[], None] = nothing, *, space: str = "") -> Generator[Path]:
    """The Python of the project's environment, for as long as a process uses it. Nobody deletes it meanwhile."""
    while True:
        python = environment_ensure(checkout, beat, space=space)
        folder = environment_folder((checkout / "uv.lock").read_bytes(), space)
        with file_lock(folder.with_suffix(".lock"), beat, shared=True):
            # It may have been deleted just before.
            if python.exists():
                yield python
                return


def last_line(text: str) -> str:
    """Where a program says what went wrong."""
    return text.strip().rsplit("\n", 1)[-1]


def process_kill(process: subprocess.Popen) -> None:
    """The process and everything it started. One that has ended may have left others behind."""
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


def memory_used(process: subprocess.Popen) -> int:
    """What a process and everything it started hold in memory. Files that are only mapped are left out, because the
    system can drop those."""
    used = 0
    with suppress(psutil.Error):
        started = psutil.Process(process.pid)
        for item in (started, *started.children(recursive=True)):
            with suppress(psutil.Error):
                held = item.memory_info()
                used += held.rss - getattr(held, "shared", 0)
    return used


def limits_check(process: subprocess.Popen, limits: Limits, seconds: float) -> None:
    if limits.seconds and seconds > limits.seconds:
        raise ApplicationError(
            _("This took longer than {minutes} minutes, which is the limit, and was stopped"),
            code="limit_seconds",
            values={"minutes": round(limits.seconds / 60)},
        )
    if limits.memory and memory_used(process) > limits.memory:
        raise ApplicationError(
            _("This needed more than {size} GB of memory, which is the limit, and was stopped"),
            code="limit_memory",
            values={"size": round(limits.memory / 1024**3, 1)},
        )


@contextmanager
def process_open(
    command: list[str], *, folder: Path, environment: dict[str, str], log: IO[bytes], room: Room | None
) -> Generator[subprocess.Popen]:
    """A process with everything it starts. It is gone at the end, whatever happens.

    Without a room it is a program of the server, and everything else runs in a jail.
    """
    with ExitStack() as held:
        if room:
            command, environment = held.enter_context(
                jailed(command, folder=folder, environment=environment, room=room)
            )
        process = subprocess.Popen(
            command, cwd=folder, env=environment, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
        try:
            yield process
        finally:
            process_kill(process)


def process_wait(
    command: list[str],
    folder: Path,
    environment: dict[str, str],
    beat: Callable[[], None],
    output: Callable[[str], None],
    *,
    room: Room | None = None,
) -> tuple[int, str]:
    """Run a process to its end. `beat` may raise, which kills the process."""
    with (
        tempfile.TemporaryFile() as log,
        process_open(command, folder=folder, environment=environment, log=log, room=room) as process,
    ):
        read, started = 0, time.monotonic()
        last = started

        def flush() -> None:
            nonlocal read
            size = os.fstat(log.fileno()).st_size
            if size > read:
                output(os.pread(log.fileno(), size - read, read).decode(errors="replace"))
                read = size

        try:
            while process.poll() is None:
                time.sleep(0.1)
                if room:
                    limits_check(process, room.limits, time.monotonic() - started)
                if time.monotonic() - last > 2:
                    beat()
                    flush()
                    last = time.monotonic()
        finally:
            flush()
        return process.returncode, os.pread(log.fileno(), 100_000, max(read - 100_000, 0)).decode(errors="replace")


def caches_folder(space: str) -> Path:
    """Where a process keeps what it need not make twice. Python runs what it finds there, so each space has its own."""
    folder = space_folder(space) if space and sandbox_active() else settings.ENVIRONMENTS_DIR
    for name in ("bytecode", "matplotlib"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    return folder


def process_environment(home: str, secrets: Mapping[str, Mapping[str, str]], space: str = "") -> dict[str, str]:
    """What project code sees. Nothing of the server's own environment is passed on.

    `secrets` are those of each connection, by field.
    """
    caches = caches_folder(space)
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
        "PYTHONPYCACHEPREFIX": str(caches / "bytecode"),
        "MPLBACKEND": "agg",
        # MLflow draws plots of an evaluation. Without this it looks for the fonts of the system each time, for half
        # a minute.
        "MPLCONFIGDIR": str(caches / "matplotlib"),
        # A wrong address should fail in seconds, not after the minutes that MLflow waits by default.
        "MLFLOW_HTTP_REQUEST_MAX_RETRIES": "3",
        # Off, unless the operator has said otherwise.
        "MLFLOW_DISABLE_TELEMETRY": os.environ.get("MLFLOW_DISABLE_TELEMETRY", "true"),
        **secrets_write(secrets),
    }


def project_room(payload: Mapping[str, Any], *, python: Path, home: Path, tenancy: Tenancy, port: int = 0) -> Room:
    """What the code of a project sees: its own files, and the snapshots that others share with it."""
    caches, data = caches_folder(tenancy.space), settings.LOCAL_DATA_DIR / payload["folder"]
    data.mkdir(parents=True, exist_ok=True)
    read = [python.parent.parent, settings.ENVIRONMENTS_DIR / "package", Path(payload["checkout"])]
    read += [settings.PACKAGE_DIR / "datenstrecke"]
    write = [home, caches / "bytecode", caches / "matplotlib"]
    if "://" not in payload["store"]:
        store = Path(payload["store"]) / payload["folder"]
        store.mkdir(parents=True, exist_ok=True)
        read += [Path(item["file"]).parent for item in payload["shared"].values() if item["file"]]
        # A notebook session only reads snapshots.
        (read if payload["task"] == "session" else write).append(store)
    # Only a step writes to a connection.
    (write if payload["task"] == "node" else read).append(data)
    return Room(
        read=tuple(path for path in read if path.exists()), write=tuple(write), limits=tenancy.limits, port=port
    )


def answer_read(file: Path) -> dict[str, Any] | None:
    """What a process has written for the server. It can be anything, also something that isn't a file."""
    if file.is_symlink() or not file.is_file():
        return None
    if file.stat().st_size > ANSWER_SIZE:
        raise ApplicationError(_("The answer is too large"), code="answer_size")
    return json.loads(file.read_text())


def runtime_run(
    *,
    checkout: Path,
    payload: dict[str, Any],
    secrets: Mapping[str, Mapping[str, str]],
    tenancy: Tenancy,
    beat: Callable[[], None] = nothing,
    output: Callable[[str], None] = nothing,
) -> dict[str, Any]:
    """Run one task and return its answer. An error in the project is an ApplicationError."""
    with ExitStack() as held:
        python = held.enter_context(environment_open(checkout, beat, space=tenancy.space))
        home = Path(held.enter_context(tempfile.TemporaryDirectory(prefix="datenstrecke-")))
        result, file = home / "result.json", home / "payload.json"
        payload = {**payload, "checkout": str(checkout), "result": str(result)}
        payload["tracking_uri"] = held.enter_context(gateway_open(home, workspace=payload["workspace"]))
        file.write_text(json.dumps(payload, default=str))
        environment = {**process_environment(str(home), secrets, tenancy.space), PAYLOAD: str(file)}
        command = [str(python), "-m", "datenstrecke.runs.runtime", str(file)]
        room = project_room(payload, python=python, home=home, tenancy=tenancy)
        code, tail = process_wait(command, checkout, environment, beat, output, room=room)
        answer = answer_read(result)
        if answer is None:
            reason = "ran out of memory or was killed" if code in (-9, 137) else f"ended with code {code}"
            raise InfrastructureError(f"The process {reason}. {last_line(tail)}".strip())
    if not answer["ok"]:
        if answer["retryable"]:
            raise InfrastructureError(answer["error"])
        raise ApplicationError(answer["error"], code="project_error")
    return answer["value"]
