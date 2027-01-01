"""Starts `datenstrecke.runs.runtime` in the environment of a project. Nothing else runs project code."""

import json
import os
import tempfile
from collections.abc import Callable, Mapping
from contextlib import ExitStack, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.environments import environment_open
from datenstrecke.integrations.gateway import gateway_open
from datenstrecke.integrations.processes import last_line, nothing, process_wait
from datenstrecke.integrations.sandbox import Limits, Room, sandbox_active
from datenstrecke.integrations.spaces import space_folder
from datenstrecke.runs.payload import PAYLOAD, secrets_write

ANSWER_SIZE = 100 * 1024**2


@dataclass(frozen=True)
class Tenancy:
    """Whose code runs: the organisation that it may share packages with, and how much that one may take."""

    space: str
    limits: Limits = field(default_factory=Limits)


class InfrastructureError(Exception):
    """The process, the disk or the network failed. Temporal tries again."""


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
