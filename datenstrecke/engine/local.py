"""A project folder on a laptop or in CI: its bindings, pointers and snapshots live in the folder."""

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from datenstrecke.engine.connections import Connection
from datenstrecke.engine.connections.local import Local
from datenstrecke.engine.documents import document_load, plain
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.project import MANIFEST, Project, files_read, project_load
from datenstrecke.engine.steps import modules_forget
from datenstrecke.engine.store import Store
from datenstrecke.engine.tracking import Tracker

BINDINGS = "connections.yaml"
CONNECTION = member_adapter(Connection)


def root_find(start: Path) -> Path:
    for folder in [start.resolve(), *start.resolve().parents]:
        if (folder / MANIFEST).exists():
            return folder
    raise DefinitionError(f"No {MANIFEST} in {start} or above it")


def secret_fill(value: Any) -> Any:
    """`env:NAME` reads an environment variable, so no secret is written into the file."""
    if isinstance(value, str) and value.startswith("env:"):
        name = value.removeprefix("env:")
        if name not in os.environ:
            raise DefinitionError(f"{BINDINGS} needs the environment variable {name}")
        return os.environ[name]
    return value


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

    def load(self) -> Project:
        modules_forget(self.root)
        return project_load(files_read(self.root), self.root)

    def connections(self) -> dict[str, Connection]:
        """The bindings for local runs. The server has its own and does not read this file."""
        file = self.root / BINDINGS
        given = plain(document_load(file.read_text())) if file.exists() else {}
        found: dict[str, Connection] = {"project": Local(root=str(self.root / "data"))}
        for name, value in given.items():
            values = {key: secret_fill(item) for key, item in value.items()}
            if values.get("type") == "local":
                values["root"] = str(self.root / values["root"])
            try:
                found[name] = CONNECTION.validate_python(values)
            except ValidationError as error:
                raise DefinitionError(f"{BINDINGS}: {name}: {error.errors()[0]['msg']}") from error
        return found

    def context(self, project: Project, run_date: date | None = None, params: dict[str, Any] | None = None) -> Context:
        values = project.manifest.values(self.environment, params or {}) if project.manifest else {}
        return Context(
            run_date=run_date or date.today(),
            environment=self.environment,
            params=values,
            connections=self.connections(),
            root=self.root,
        )

    def store(self) -> Store:
        return Store(str(self.state / "store"), self.root.name)

    def tracker(self) -> Tracker:
        return Tracker.local(self.state / "mlflow")

    def current(self) -> dict[str, str]:
        return json.loads(self.pointer_file.read_text()) if self.pointer_file.exists() else {}

    def publish(self, data: str, fingerprint: str) -> None:
        """Make a snapshot the current one of its data node."""
        self.pointer_file.parent.mkdir(parents=True, exist_ok=True)
        self.pointer_file.write_text(json.dumps({**self.current(), data: fingerprint}, indent=2))
