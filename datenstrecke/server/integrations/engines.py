"""Processes of the engine. Each one runs a single task, and some of them are started before there is one."""

import asyncio
import json
import tempfile
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

import structlog

from datenstrecke.engine.standby import MODULES
from datenstrecke.server.integrations.processes import Output, process_follow, process_kill, process_start

logger = structlog.get_logger(__name__)

IDLE = 15 * 60
"""Seconds after which nobody expects another task for an environment."""


@dataclass
class Engine:
    """A process that loads the engine, and then waits for its task."""

    process: asyncio.subprocess.Process
    folder: tempfile.TemporaryDirectory
    log: IO[bytes]
    ahead: list[str]
    """The modules that it loads before it has a task."""

    @property
    def home(self) -> Path:
        return Path(self.folder.name)

    async def tell(self, line: Any) -> None:
        """A process that has already failed says why in its log."""
        assert self.process.stdin
        with suppress(ConnectionError):
            self.process.stdin.write(json.dumps(line).encode() + b"\n")
            await self.process.stdin.drain()

    async def run(self, payload: Path, checkout: Path, secrets: dict[str, str], output: Output) -> tuple[int, str]:
        """The exit code and the end of the log."""
        await self.tell({"payload": str(payload), "folder": str(checkout), "secrets": secrets})
        return await process_follow(self.process, self.log, output)

    def modules(self) -> list[str] | None:
        """The large libraries that the task has loaded. Nothing is known when it did not end by itself."""
        file = self.home / MODULES
        return json.loads(file.read_text()) if file.exists() else None

    async def close(self) -> None:
        if self.process.returncode is None:
            await process_kill(self.process)
        self.log.close()
        self.folder.cleanup()


async def engine_start(python: Path, environment: dict[str, str], modules: list[str]) -> Engine:
    folder = tempfile.TemporaryDirectory(prefix="datenstrecke-", ignore_cleanup_errors=True)
    # Temporary files and settings of libraries belong to one task.
    own = {**environment, "HOME": folder.name, "TMPDIR": folder.name}
    command, log = [str(python), "-m", "datenstrecke.engine.standby"], tempfile.TemporaryFile()  # noqa: SIM115
    process = await process_start(command, Path(folder.name), own, log, stdin=asyncio.subprocess.PIPE)
    engine = Engine(process, folder, log, modules)
    await engine.tell(modules)
    return engine


type Place = tuple[Path, bool]
"""The Python of an environment, and whether the engine loads large libraries ahead."""


@dataclass
class Reserve:
    """Engines that are ready for the next task, for the environments that were used last.

    A worker for previews and checks keeps some, because a person waits for them. Nobody waits for the second that a
    step of a build takes to start, so the other workers keep none.

    A check of a flow with a model needs libraries that take seconds to load, and a preview of rows does not. So an
    environment can have an engine for each of the two, and no task uses up what another one is waiting for.
    """

    size: int = 0
    ready: dict[Place, Engine] = field(default_factory=dict)
    watching: dict[Place, asyncio.Task[None]] = field(default_factory=dict)
    modules: dict[tuple[Path, str], list[str]] = field(default_factory=dict)
    """The large libraries that a kind of task has loaded in an environment."""

    @asynccontextmanager
    async def engine(self, python: Path, environment: dict[str, str], task: str) -> AsyncGenerator[Engine]:
        """An engine for one task of a kind. Afterwards the next one gets ready."""
        place = (python, bool(self.modules.get((python, task))))
        engine = await self.take(place) or await engine_start(python, environment, [])
        try:
            yield engine
            # What was loaded ahead says nothing about the task.
            if not engine.ahead and (found := engine.modules()) is not None:
                self.modules[python, task] = found
        finally:
            await asyncio.shield(engine.close())
            modules = self.modules.get((python, task), [])
            place = (python, bool(modules))
            if self.size and place not in self.watching:
                self.watching[place] = asyncio.create_task(self.keep(place, environment, modules))

    async def take(self, place: Place) -> Engine | None:
        """Nothing when none is ready, or when it has died in the meantime."""
        if place not in self.ready:
            return None
        self.watching.pop(place).cancel()
        engine = self.ready.pop(place)
        if engine.process.returncode is None:
            return engine
        await engine.close()
        return None

    async def keep(self, place: Place, environment: dict[str, str], modules: list[str]) -> None:
        """Start an engine, and end it when nobody has needed it for a while."""
        while len(self.ready) >= self.size:
            await self.drop(next(iter(self.ready)))
        engine = await engine_start(place[0], environment, modules)
        self.ready[place] = engine
        with suppress(TimeoutError):
            await asyncio.wait_for(asyncio.shield(engine.process.wait()), IDLE)
        del self.ready[place], self.watching[place]
        await engine.close()

    async def drop(self, place: Place) -> None:
        if engine := await self.take(place):
            await engine.close()

    async def close(self) -> None:
        self.size = 0
        for place in list(self.ready):
            await self.drop(place)


RESERVE = Reserve()
"""The engines of this process. `worker.py` says how many it keeps."""
