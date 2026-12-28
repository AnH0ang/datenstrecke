"""A project folder on a laptop or in CI: its bindings, pointers and snapshots live in the folder."""

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from datenstrecke.engine.connections import BaseConnection
from datenstrecke.engine.connections.local import Local
from datenstrecke.engine.connections.missing import MissingConnection
from datenstrecke.engine.documents import document_load, plain
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.flow import MANIFEST
from datenstrecke.engine.loading import files_read, project_load
from datenstrecke.engine.plugins import broken_shown
from datenstrecke.engine.project import Project
from datenstrecke.engine.steps.loading import modules_forget
from datenstrecke.engine.store import Store
from datenstrecke.engine.tracking import Tracker
from datenstrecke.engine.workspace import Workspace

BINDINGS = "connections.yaml"


def root_find(start: Path) -> Path:
    for folder in [start.resolve(), *start.resolve().parents]:
        if (folder / MANIFEST).exists():
            return folder
    raise DefinitionError(f"No {MANIFEST} in {start} or above it")


@dataclass(frozen=True)
class LocalProject:
    root: Path
    environment: str = "dev"

    @property
    def state(self) -> Path:
        return self.root / ".datenstrecke"

    @property
    def pointer_file(self) -> Path:
        return self.state / "pointers" / f"{self.environment.replace('/', '__')}.json"

    def store(self) -> Store:
        return Store(str(self.state / "store"), self.root.name)

    def tracker(self) -> Tracker:
        return Tracker.local(self.state / "mlflow")

    def load(self) -> Project:
        modules_forget(self.root)
        return project_load(files_read(self.root), self.root)

    def workspace(self, run_date: date | None = None, params: dict[str, Any] | None = None) -> Workspace:
        project = self.load()
        context = Context(
            run_date=run_date or date.today(),
            environment=self.environment,
            params=project.manifest.values(self.environment, params or {}) if project.manifest else {},
            connections=self.connections(),
            root=self.root,
        )
        return Workspace(project, context, self.store(), self.tracker(), self.current())

    def connections(self) -> dict[str, BaseConnection]:
        """The bindings for local runs. The server has its own and does not read this file."""
        file = self.root / BINDINGS
        given = plain(document_load(file.read_text())) if file.exists() else {}
        found: dict[str, Any] = {"project": Local(root=str(self.root / "data"))}
        for name, value in given.items():
            if value.get("type") not in BaseConnection.registry:
                found[name] = MissingConnection(f"Unknown connection type {value.get('type')}{broken_shown()}")
                continue
            values = {key: secret_fill(item) for key, item in value.items()}
            if values.get("type") == "local":
                values["root"] = str(self.root / values["root"])
            elif str(values.get("url", "")).startswith("sqlite:///"):
                # Three slashes lead to a path in the project folder, and four to one from the root of the disk.
                values["url"] = f"sqlite:///{self.root / values['url'].removeprefix('sqlite:///')}"
            try:
                found[name] = BaseConnection.parse(values)
            except ValidationError as error:
                message = error.errors()[0]["msg"].removeprefix("Value error, ")
                raise DefinitionError(f"{BINDINGS}: {name}: {message}") from error
        return found

    def current(self) -> dict[str, str]:
        return json.loads(self.pointer_file.read_text()) if self.pointer_file.exists() else {}

    def publish(self, dataset: str, fingerprint: str) -> None:
        """Make a snapshot the current one of its dataset."""
        self.pointer_file.parent.mkdir(parents=True, exist_ok=True)
        self.pointer_file.write_text(json.dumps({**self.current(), dataset: fingerprint}, indent=2))


def secret_fill(value: Any) -> Any:
    """`env:NAME` reads an environment variable, so no secret is written into the file."""
    if not (isinstance(value, str) and value.startswith("env:")):
        return value
    name = value.removeprefix("env:")
    if name not in os.environ:
        raise DefinitionError(f"{BINDINGS} needs the environment variable {name}")
    return os.environ[name]
