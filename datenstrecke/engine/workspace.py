"""A project in one environment, and what its transforms read there."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Manifest, Store
from datenstrecke.engine.tracking import Tracker
from datenstrecke.engine.transforms import BaseLazyTransform


@dataclass(frozen=True)
class Workspace:
    project: Project
    context: Context
    store: Store
    tracker: Tracker
    current: dict[str, str] = field(default_factory=dict)
    """Dataset to the fingerprint of its current snapshot: the pointers of the environment."""
    planned: Mapping[str, str] = field(default_factory=dict)
    """Dataset to the fingerprint that the plan gives it."""
    limit: int | None = None
    """Rows that are read of each source. None reads everything."""
    preview: bool = False
    """Whether the rows are only looked at."""

    def under(self, planned: Mapping[str, str], limit: int | None = None, *, preview: bool = False) -> "Workspace":
        """The same workspace, reading the snapshots of a plan."""
        return replace(self, planned=planned, limit=limit, preview=preview)

    def snapshot(self, dataset: str) -> Manifest | None:
        """The current snapshot, which may be older than the definitions."""
        return self.store.manifest_get(dataset, self.current[dataset]) if dataset in self.current else None

    def snapshot_planned(self, dataset: str) -> Manifest | None:
        """The snapshot that fits the definitions, if it was built."""
        return self.store.manifest_get(dataset, self.planned[dataset]) if dataset in self.planned else None

    def frame(self, dataset: str) -> pl.LazyFrame:
        """The rows of a dataset: a scan of its snapshot or of its connection, or the plan of what writes it."""
        manifest = self.snapshot_planned(dataset) if self.project.stored(dataset) else None
        if manifest and manifest.output:
            return self.cut(self.store.scan(manifest))
        if dataset not in self.project.origins:
            return self.cut(self.project.datasets[dataset].scan(self.context))
        name, port = self.project.origins[dataset]
        transform = self.project.transforms[name]
        if not isinstance(transform, BaseLazyTransform):
            raise StepError(f"{dataset} has not been built yet")
        return self.compile(name, transform)[port]

    def cut(self, frame: pl.LazyFrame) -> pl.LazyFrame:
        return frame if self.limit is None else frame.head(self.limit)

    def compile(self, name: str, transform: BaseLazyTransform) -> Frames:
        """The plans of a transform's outputs, by port."""
        return transform.compile(*self.inputs(name))

    def inputs(self, name: str) -> tuple[Frames, Context]:
        """The tables that a transform reads, by port, and a context that holds the models it reads."""
        frames: Frames = {}
        models: dict[str, Model] = {}
        for port, dataset in self.project.transforms[name].inputs.items():
            # What a Python function returns is known for sure only once it ran.
            manifest = self.snapshot_planned(dataset)
            if self.project.kinds[dataset] == "model" or (manifest and manifest.model):
                models[port] = self.model(dataset)
            else:
                frames[port] = self.frame(dataset)
        return frames, replace(self.context, models=models)

    def model(self, dataset: str) -> Model:
        # A preview with an unsaved change upstream still shows the current model.
        manifest = self.snapshot_planned(dataset) or (self.snapshot(dataset) if self.preview else None)
        if manifest is None or manifest.model is None:
            raise StepError(f"The model {dataset} has not been trained yet")
        return self.tracker.model_load(manifest.model, manifest.metrics, self.store.sample_get(manifest))
