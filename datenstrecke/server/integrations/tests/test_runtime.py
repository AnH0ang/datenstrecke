"""Processes as a worker starts them."""

import asyncio
import os
import sys
import time

import pytest

from datenstrecke.server.integrations.processes import process_wait
from datenstrecke.server.integrations.runtime import environment_ensure, file_lock
from datenstrecke.server.lib.exceptions import ApplicationError


async def test_the_output_of_a_process_is_handed_on(tmp_path):
    parts = []

    async def output(text):
        parts.append(text)

    command = [sys.executable, "-c", "import os; print('hello'); print(os.environ['WHO'])"]
    code, tail = await process_wait(command, tmp_path, {"WHO": "Olga"}, output)
    assert (code, tail, "".join(parts)) == (0, "hello\nOlga\n", "hello\nOlga\n")
    assert (await process_wait([sys.executable, "-c", "raise SystemExit(3)"], tmp_path, {}, output))[0] == 3


async def test_a_cancelled_task_takes_its_process_along(tmp_path):
    """And everything that the process has started, so that nobody writes a snapshot after a run was cancelled."""
    script = (
        "import subprocess, sys, pathlib, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "pathlib.Path('pid').write_text(str(child.pid))\n"
        "time.sleep(60)\n"
    )

    async def output(text):
        return None

    task = asyncio.create_task(process_wait([sys.executable, "-c", script], tmp_path, dict(os.environ), output))
    while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text():
        await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    pid = int((tmp_path / "pid").read_text())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        await asyncio.sleep(0.05)
    pytest.fail("The process of the process is still there")


async def test_one_holder_of_a_lock_at_a_time(tmp_path):
    order = []

    async def hold(name):
        async with file_lock(tmp_path / "x.lock"):
            order.append(f"{name} in")
            await asyncio.sleep(0.05)
            order.append(f"{name} out")

    await asyncio.gather(hold("a"), hold("b"))
    assert [item.split()[1] for item in order] == ["in", "out", "in", "out"]


async def test_an_environment_needs_a_lockfile(server, tmp_path):
    with pytest.raises(ApplicationError, match=r"no uv\.lock"):
        await environment_ensure(tmp_path)
    (tmp_path / "uv.lock").write_text("nonsense")
    with pytest.raises(ApplicationError, match="cannot be installed"):
        await environment_ensure(tmp_path)
