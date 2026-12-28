"""Loads the engine, waits for one task on the standard input, and runs it.

Loading takes longer than most checks and previews, so a server can start this process before there is a task. It runs
a single one and ends, so that no project ever meets what the code of another one left behind.
"""

import json
import os
import sys
from contextlib import suppress
from importlib import import_module
from pathlib import Path

from datenstrecke.engine.payload import PAYLOAD
from datenstrecke.engine.runtime import main

LARGE = ("mlflow", "pandas", "scipy", "sklearn")
"""Libraries that only some tasks need, and that take seconds to load."""
MODULES = "modules.json"
"""What the task has loaded, in a file beside its payload."""


def modules_load(names: list[str]) -> None:
    """Load what the last task of this environment needed. The next one is often the same again."""
    for name in names:
        if name.partition(".")[0] in LARGE:
            with suppress(Exception):
                import_module(name)


def modules_loaded() -> list[str]:
    """In the order in which they were loaded."""
    return [name for name in sys.modules if name.partition(".")[0] in LARGE]


def task_wait() -> None:
    """The first line names modules, and the second one the task. Without a second one the server is gone."""
    modules_load(json.loads(sys.stdin.readline() or "[]"))
    line = sys.stdin.readline()
    if not line:
        return
    task = json.loads(line)
    # The code of a project finds an empty input and its own folder, as if the process had started there.
    os.dup2(os.open(os.devnull, os.O_RDONLY), sys.stdin.fileno())
    os.environ.update(task["secrets"])
    os.environ[PAYLOAD] = task["payload"]
    os.chdir(task["folder"])
    sys.path[0] = task["folder"]
    main(task["payload"])
    Path(task["payload"]).with_name(MODULES).write_text(json.dumps(modules_loaded()))


if __name__ == "__main__":
    task_wait()
