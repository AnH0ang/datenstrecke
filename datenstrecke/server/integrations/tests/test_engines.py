"""Engines that wait for a task. These tests start real processes."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from datenstrecke.server.integrations import engines
from datenstrecke.server.integrations.engines import Reserve, engine_start
from datenstrecke.server.integrations.processes import nothing
from datenstrecke.server.integrations.runtime import process_environment

PYTHON = Path(sys.executable)


@pytest.fixture
async def reserve():
    found = Reserve(1)
    yield found
    await found.close()


async def ready(reserve):
    """Wait for the next engine."""
    async with asyncio.timeout(10):
        while not reserve.ready:
            await asyncio.sleep(0.01)
    return next(iter(reserve.ready.values()))


async def test_an_engine_is_started_ahead_and_runs_one_task(server, reserve, tmp_path):
    async with reserve.engine(PYTHON, process_environment(), "preview") as first:
        assert not reserve.ready
    assert (first.process.returncode is not None, first.home.exists()) == (True, False)
    waiting = await ready(reserve)
    async with reserve.engine(PYTHON, process_environment(), "preview") as second:
        assert second is waiting
        # The payload makes no sense, so the process says so. It got its task and ended.
        payload = second.home / "payload.json"
        payload.write_text("{}")
        code, tail = await second.run(payload, tmp_path, {"SECRET": "x"}, nothing)
        assert (code, "ValidationError" in tail) == (1, True)
    assert await ready(reserve) is not second


async def test_an_engine_that_has_died_is_not_used(server, reserve):
    async with reserve.engine(PYTHON, process_environment(), "preview"):
        pass
    waiting = await ready(reserve)
    waiting.process.kill()
    await waiting.process.wait()
    async with reserve.engine(PYTHON, process_environment(), "preview") as engine:
        assert (engine is waiting, engine.process.returncode) == (False, None)


async def test_a_task_with_large_libraries_has_an_engine_of_its_own(server, reserve):
    reserve.size = 2
    reserve.modules[PYTHON, "inspect"] = ["scipy"]
    for task in ("preview", "inspect"):
        async with reserve.engine(PYTHON, process_environment(), task):
            pass
    async with asyncio.timeout(10):
        while len(reserve.ready) < 2:
            await asyncio.sleep(0.01)
    light, large = reserve.ready[PYTHON, False], reserve.ready[PYTHON, True]
    assert (light.ahead, large.ahead) == ([], ["scipy"])
    async with reserve.engine(PYTHON, process_environment(), "preview") as engine:
        assert engine is light
    async with reserve.engine(PYTHON, process_environment(), "inspect") as engine:
        assert engine is large


async def test_an_engine_ends_with_its_server(server):
    """The end of the server closes the input of the process, also when the server was killed."""
    engine = await engine_start(PYTHON, process_environment(), [])
    assert engine.process.stdin
    engine.process.stdin.close()
    assert await asyncio.wait_for(engine.process.wait(), 20) == 0
    await engine.close()


async def test_what_the_last_task_loaded_is_loaded_ahead(server):
    engine = await engine_start(PYTHON, process_environment(), ["sklearn.tree", "scipy.nothing", "antigravity"])
    payload = engine.home / "payload.json"
    task = {
        "project": "shop",
        "environment": "work",
        "commit": "c",
        "run_date": "2026-01-01",
        "task": "browse",
        "store": str(engine.home),
    }
    payload.write_text(json.dumps({**task, "checkout": str(engine.home), "result": str(engine.home / "result.json")}))
    await engine.run(payload, engine.home, {}, nothing)
    modules = engine.modules()
    assert modules
    assert "sklearn.tree" in modules
    assert "antigravity" not in modules
    await engine.close()


async def test_only_the_last_environments_have_one(monkeypatch):
    class Nobody:
        def __init__(self) -> None:
            self.open, self.ahead = True, []
            self.process = type("Process", (), {"returncode": None, "wait": staticmethod(asyncio.Event().wait)})

        def modules(self) -> list[str]:
            return []

        async def close(self) -> None:
            self.open = False

    async def start(python, environment, modules):
        return Nobody()

    monkeypatch.setattr(engines, "engine_start", start)
    monkeypatch.setattr(engines, "IDLE", 0.2)
    reserve = Reserve(2)
    for name in ("a", "b", "c"):
        async with reserve.engine(Path(name), {}, "preview"):
            pass
        await asyncio.sleep(0.01)
    assert [python.name for python, _ in reserve.ready] == ["b", "c"]
    # Nobody comes back, so they end after a while.
    kept = list(reserve.ready.values())
    await asyncio.sleep(0.4)
    assert (reserve.ready, reserve.watching, [engine.open for engine in kept]) == ({}, {}, [False, False])
