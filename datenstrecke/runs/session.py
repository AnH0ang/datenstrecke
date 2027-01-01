"""What `ds.dataset()` and `ds.model()` read: a server payload, or the project folder around the caller."""

import os
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from datenstrecke.core.exceptions import StepError
from datenstrecke.learning.model import Model
from datenstrecke.learning.tracking import Tracker
from datenstrecke.projects.local import LocalProject, root_find
from datenstrecke.runs.payload import PAYLOAD, Payload
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.snapshots.store import Store


@dataclass(frozen=True)
class Session:
    store: Store
    tracker: Tracker
    current: dict[str, str]
    environment: str

    @classmethod
    def open(cls) -> "Session":
        if PAYLOAD in os.environ:
            payload = Payload.model_validate_json(Path(os.environ[PAYLOAD]).read_text())
            return cls(payload.store_open(), payload.tracker(), payload.current, payload.environment)
        local = LocalProject(root_find(Path.cwd()), os.environ.get("DATENSTRECKE_ENV", "dev"))
        return cls(local.store(), local.tracker(), local.current(), local.environment)

    def manifest(self, name: str) -> Manifest:
        found = self.store.manifest_get(name, self.current[name]) if name in self.current else None
        if found is None:
            raise StepError(f"{name} has no snapshot in {self.environment}. Build it first")
        return found

    def dataset(self, name: str) -> pl.LazyFrame:
        return self.store.scan(self.manifest(name))

    def model(self, name: str) -> Model:
        manifest = self.manifest(name)
        if manifest.model is None:
            raise StepError(f"{name} is not a model")
        return self.tracker.model_load(manifest.model, manifest.metrics, self.store.sample_get(manifest))
