"""Processes that the server starts, and what they write."""

import asyncio
import os
import signal
import tempfile
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from typing import IO

type Output = Callable[[str], Awaitable[None]]


async def nothing(text: str) -> None:
    return None


def last_line(text: str) -> str:
    """Where a program says what went wrong."""
    return text.strip().rsplit("\n", 1)[-1]


async def process_kill(process: asyncio.subprocess.Process) -> None:
    """The process and everything it started."""
    for sign in (signal.SIGTERM, signal.SIGKILL):
        with suppress(ProcessLookupError):
            os.killpg(process.pid, sign)
        with suppress(TimeoutError):
            await asyncio.wait_for(process.wait(), 5)
            return


async def process_start(
    command: list[str], folder: Path, environment: dict[str, str], log: IO[bytes], *, stdin: int | None = None
) -> asyncio.subprocess.Process:
    """In a session of its own, so that a signal also reaches what the process starts."""
    return await asyncio.create_subprocess_exec(
        *command,
        cwd=folder,
        env=environment,
        stdin=stdin,
        stdout=log,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,
    )


async def process_follow(process: asyncio.subprocess.Process, log: IO[bytes], output: Output) -> tuple[int, str]:
    """Wait for the end of a process, and hand on every two seconds what it wrote. A cancelled task kills it."""
    read = 0
    try:
        while process.returncode is None:
            with suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(process.wait()), 2)
            read = await log_forward(log, read, output)
    except BaseException:
        await asyncio.shield(process_kill(process))
        await log_forward(log, read, output)
        raise
    return process.returncode, os.pread(log.fileno(), 100_000, max(read - 100_000, 0)).decode(errors="replace")


async def process_wait(
    command: list[str], folder: Path, environment: dict[str, str], output: Output = nothing
) -> tuple[int, str]:
    """Run a process to its end."""
    with tempfile.TemporaryFile() as log:
        return await process_follow(await process_start(command, folder, environment, log), log, output)


async def log_forward(log: IO[bytes], read: int, output: Output) -> int:
    """Hand on what is new in a log. Returns how much of it has been read."""
    size = os.fstat(log.fileno()).st_size
    if size > read:
        await output(os.pread(log.fileno(), size - read, read).decode(errors="replace"))
    return size
