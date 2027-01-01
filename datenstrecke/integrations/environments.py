"""The Python environments of projects, which uv installs from their lockfiles."""

import fcntl
import hashlib
import os
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.processes import nothing, process_wait
from datenstrecke.integrations.sandbox import sandbox_active
from datenstrecke.integrations.spaces import space_folder
from datenstrecke.integrations.uv import problem_of, uv_environment, uv_room

READY = ".ready"
"""Marks an environment that is complete. Its time says when somebody needed the environment last."""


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
