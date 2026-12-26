"""What a transform reads: scans of snapshots, rows in a connection, or the plans of data nodes that keep none."""

from dataclasses import dataclass, field, replace

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning import Model
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Manifest, Store
from datenstrecke.engine.tracking import Tracker
from datenstrecke.engine.transforms import LazyTransform


@dataclass
class Workspace:
    project: Project
    context: Context
    store: Store
    tracker: Tracker
    fingerprints: dict[str, str]
    """Data node to the fingerprint of the plan."""
    current: dict[str, str] = field(default_factory=dict)
    limit: int | None = None
    """Rows that each input contributes to a preview. None reads everything."""

    def manifest(self, data: str) -> Manifest | None:
        return self.store.manifest_get(data, self.fingerprints[data]) if data in self.fingerprints else None

    def frame(self, data: str) -> pl.LazyFrame:
        """The rows of a data node."""
        manifest = self.manifest(data) if self.project.stored(data) else None
        if manifest and manifest.output:
            return self.cut(self.store.scan(manifest))
        if data not in self.project.origins:
            return self.cut(self.project.data[data].scan(self.context))
        name, port = self.project.origins[data]
        if not isinstance(self.project.transforms[name], LazyTransform):
            raise StepError(f"{data} has not been built yet")
        frames = self.compile(name)
        if port not in frames:
            raise StepError(f"{name} gives no {port}")
        return frames[port]

    def compile(self, name: str, transform: LazyTransform | None = None) -> Frames:
        """The plans of a transform's outputs, by port."""
        found = transform or self.project.transforms[name]
        assert isinstance(found, LazyTransform)
        frames, models = self.inputs(name)
        return found.compile(frames, replace(self.context, models=models))

    def inputs(self, name: str) -> tuple[Frames, dict[str, Model]]:
        """Datasets and models of a transform, by port."""
        frames: Frames = {}
        models: dict[str, Model] = {}
        for port, data in self.project.transforms[name].inputs.items():
            if self.gives_model(data):
                models[port] = self.model(data)
            else:
                frames[port] = self.frame(data)
        return frames, models

    def gives_model(self, data: str) -> bool:
        if self.project.kinds[data] == "model":
            return True
        # What a Python function returns is known for sure only once it ran.
        manifest = self.manifest(data)
        return bool(manifest and manifest.model)

    def model(self, data: str) -> Model:
        manifest = self.manifest(data)
        if manifest is None and self.limit is not None and data in self.current:
            # A preview with an unsaved change upstream still shows the current model.
            manifest = self.store.manifest_get(data, self.current[data])
        if manifest is None or manifest.model is None:
            raise StepError(f"The model {data} has not been trained yet")
        return self.tracker.model_load(manifest.model, manifest.metrics)

    def cut(self, frame: pl.LazyFrame) -> pl.LazyFrame:
        return frame if self.limit is None else frame.head(self.limit)
