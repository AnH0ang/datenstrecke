from dataclasses import dataclass
from typing import Any

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.metrics import MINIMIZED, metrics_sort
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.notebook import notebook_write
from datenstrecke.projects.models import Project
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.selectors.reports import report_shown


@dataclass(frozen=True)
class Training:
    """How a version came about: what it was chosen from, and how it did on each part of the rows."""

    snapshot: Snapshot
    granted: bool = False
    """Whether the values of the data may be shown."""

    @property
    def report(self) -> dict[str, Any]:
        """A version from before a part of the report was recorded has none of it."""
        return report_shown(report=self.snapshot.manifest.get("report"), granted=self.granted) or {}

    @property
    def folds(self) -> list[dict[str, float]]:
        return [metrics_sort(fold, self.metric) for fold in self.report.get("folds", [])]

    @property
    def leaderboard(self) -> list[dict[str, Any]]:
        return [
            entry | {"metrics": metrics_sort(entry["metrics"], self.metric)}
            for entry in self.report.get("leaderboard", [])
        ]

    @property
    def trials(self) -> list[dict[str, Any]]:
        return self.report.get("trials", [])

    @property
    def classes(self) -> list[dict[str, Any]]:
        return self.report.get("classes", [])

    @property
    def clusters(self) -> dict[str, Any] | None:
        return self.report.get("clusters")

    @property
    def anomalies(self) -> dict[str, Any] | None:
        return self.report.get("anomalies")

    @property
    def forecast(self) -> dict[str, Any] | None:
        return self.report.get("forecast")

    @property
    def metric(self) -> str:
        return next(iter(self.snapshot.metrics), "")

    @property
    def minimize(self) -> bool:
        return self.metric in MINIMIZED or self.snapshot.manifest["model"].get("minimize", False)


def model_training_get(*, project: Project, node: str, fingerprint: str, granted: bool = False) -> Training:
    return Training(model_version_get(project=project, node=node, fingerprint=fingerprint), granted)


def model_notebook_get(*, project: Project, node: str, fingerprint: str) -> str:
    """The training code of a version, as a notebook."""
    snapshot = model_version_get(project=project, node=node, fingerprint=fingerprint)
    try:
        return notebook_write(node, ModelManifest.model_validate(snapshot.manifest["model"]))
    except DefinitionError as error:
        raise ApplicationError(error.message, code="no_code") from error
