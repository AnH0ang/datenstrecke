"""Starts programs, and ends them with everything that they have started."""

import os
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Generator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import IO, Any

import psutil
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.sandbox import Limits, Room, jailed


def nothing(*_: Any) -> None:
    return None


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
