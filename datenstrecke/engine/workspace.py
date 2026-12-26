"""Inputs of a node: scans of snapshots, or the inlined plans of nodes that write none."""

from dataclasses import dataclass, field, replace

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning import Model
from datenstrecke.engine.nodes import LazyNode
from datenstrecke.engine.nodes.python import Python
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Manifest, Store
from datenstrecke.engine.tracking import Tracker


@dataclass
class Workspace:
    project: Project
    context: Context
    store: Store
    tracker: Tracker
    fingerprints: dict[str, str]
    current: dict[str, str] = field(default_factory=dict)
    limit: int | None = None
    """Rows that each input contributes to a preview. None reads everything."""

    def manifest(self, name: str) -> Manifest | None:
        return self.store.manifest_get(name, self.fingerprints[name]) if name in self.fingerprints else None

    def frames(self, name: str) -> Frames:
        """The outputs of a node."""
        node = self.project.nodes[name]
        manifest = self.manifest(name) if node.stored else None
        if manifest:
            return {output: self.cut(self.store.scan(manifest, output)) for output in manifest.outputs}
        if not isinstance(node, LazyNode):
            raise StepError(f"{name} has not been built yet")
        frames = self.compile(name, node)
        return {output: self.cut(frame) for output, frame in frames.items()} if node.type == "source" else frames

    def compile(self, name: str, node: LazyNode) -> Frames:
        frames, models = self.inputs(name)
        return node.compile(frames, replace(self.context, models=models))

    def inputs(self, name: str) -> tuple[Frames, dict[str, Model]]:
        """Datasets and models of a node, by local name."""
        frames: Frames = {}
        models: dict[str, Model] = {}
        for local, reference in self.project.nodes[name].references().items():
            upstream, _, output = reference.partition(".")
            if self.gives_model(upstream):
                models[local] = self.model(upstream)
                continue
            outputs = self.frames(upstream)
            if output not in outputs:
                raise StepError(f"{upstream} has no output {output or 'without a name'}")
            frames[local] = outputs[output]
        return frames, models

    def gives_model(self, name: str) -> bool:
        node = self.project.nodes[name]
        if isinstance(node, Python):
            manifest = self.manifest(name)
            return bool(manifest and manifest.model)
        return node.kind == "model"

    def model(self, name: str) -> Model:
        manifest = self.manifest(name)
        if manifest is None and self.limit is not None and name in self.current:
            # A preview with an unsaved change upstream still shows the current model.
            manifest = self.store.manifest_get(name, self.current[name])
        if manifest is None or manifest.model is None:
            raise StepError(f"The model {name} has not been trained yet")
        return self.tracker.model_load(manifest.model, manifest.metrics)

    def cut(self, frame: pl.LazyFrame) -> pl.LazyFrame:
        return frame if self.limit is None else frame.head(self.limit)
