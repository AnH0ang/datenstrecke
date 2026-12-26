"""What `ds.dataset()` and `ds.model()` read: a server payload, or the project folder around the caller."""

import os
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning import Model
from datenstrecke.engine.local import LocalProject, root_find
from datenstrecke.engine.runtime import PAYLOAD, Payload
from datenstrecke.engine.store import Manifest, Store
from datenstrecke.engine.tracking import Tracker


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
            tracker = Tracker(uri=payload.tracking_uri, workspace=payload.workspace or None)
            return cls(Store(payload.store, payload.project), tracker, payload.current, payload.environment)
        local = LocalProject(root_find(Path.cwd()), os.environ.get("DATENSTRECKE_ENV", "dev"))
        return cls(local.store(), local.tracker(), local.current(), local.environment)

    def manifest(self, name: str) -> Manifest:
        found = self.store.manifest_get(name, self.current[name]) if name in self.current else None
        if found is None:
            raise StepError(f"{name} has no snapshot in {self.environment}. Build it first")
        return found

    def dataset(self, reference: str) -> pl.LazyFrame:
        name, _, output = reference.partition(".")
        return self.store.scan(self.manifest(name), output)

    def model(self, name: str) -> Model:
        manifest = self.manifest(name)
        if manifest.model is None:
            raise StepError(f"{name} is not a model")
        return self.tracker.model_load(manifest.model, manifest.metrics)
