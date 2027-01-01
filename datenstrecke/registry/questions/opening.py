"""What was measured by an evaluation: the very version, and the very rows."""

import polars as pl

from datenstrecke.core.exceptions import StepError
from datenstrecke.learning.model import Model
from datenstrecke.registry.questions.base import model_open, rows_open
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Manifest

GONE = "The rows of this evaluation are not there any more. Build it again to see them"


def evaluated_model(workspace: Workspace, manifest: Manifest) -> Model:
    for dataset, fingerprint in manifest.parts.inputs.items():
        found = workspace.store.manifest_get(dataset, fingerprint)
        if found and found.model:
            return model_open(workspace, dataset, fingerprint)
    raise StepError(GONE)


def evaluated_rows(workspace: Workspace, manifest: Manifest) -> tuple[str, pl.DataFrame]:
    """The rows with the name of their dataset."""
    for dataset, fingerprint in manifest.parts.inputs.items():
        found = workspace.store.manifest_get(dataset, fingerprint)
        frame = None if found and found.model else rows_open(workspace, dataset, fingerprint)
        if frame is not None:
            return dataset, frame
    raise StepError(GONE)
