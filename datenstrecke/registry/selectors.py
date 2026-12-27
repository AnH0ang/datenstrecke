from dataclasses import dataclass
from typing import Any

from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.metrics import MINIMIZED, metrics_sort
from datenstrecke.engine.learning.model import ModelManifest
from datenstrecke.engine.learning.notebook import notebook_write
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import CheckResult, Pointer, Snapshot


@dataclass(frozen=True)
class Version:
    """One version of a model, with the environments that use it."""

    snapshot: Snapshot
    environments: list[str]
    checks: list[CheckResult]
    evaluations: list[Snapshot]

    @property
    def importance(self) -> list[list[str | float]]:
        report = self.snapshot.manifest.get("report")
        return report["importance"] if report else []

    @property
    def lock(self) -> str:
        return self.snapshot.manifest["model"].get("lock", "")

    @property
    def estimators(self) -> list[str]:
        """What the model is made of. Empty for a version from before this was recorded."""
        recipe = self.snapshot.manifest["model"].get("recipe")
        return [member["estimator"] for member in recipe["members"]] if recipe else []

    @property
    def minimized(self) -> list[str]:
        """The metrics of which less is better."""
        model = self.snapshot.manifest["model"]
        own = {model["metric"]} if model.get("minimize") else set()
        return [name for name in self.snapshot.metrics if name in MINIMIZED | own]


@dataclass(frozen=True)
class Training:
    """How a version came about: what it was chosen from, and how it did on each part of the rows."""

    snapshot: Snapshot

    @property
    def report(self) -> dict[str, Any]:
        """A version from before a part of the report was recorded has none of it."""
        return self.snapshot.manifest.get("report") or {}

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
    def metric(self) -> str:
        return next(iter(self.snapshot.metrics), "")

    @property
    def minimize(self) -> bool:
        return self.metric in MINIMIZED or self.snapshot.manifest["model"].get("minimize", False)


def model_version_list(*, project: Project, node: str) -> list[Version]:
    built = Snapshot.objects.filter(project=project).order_by("-built_at")
    snapshots = list(built.filter(node=node, kind=Snapshot.Kind.MODEL))
    pointers = Pointer.objects.filter(project=project, node=node)
    used: dict[str, list[str]] = {}
    for pointer in pointers:
        used.setdefault(pointer.fingerprint, []).append(pointer.environment)
    measured: dict[str, list[Snapshot]] = {}
    for evaluation in built.filter(kind=Snapshot.Kind.EVALUATION):
        for fingerprint in evaluation.manifest["parts"]["inputs"].values():
            measured.setdefault(fingerprint, []).append(evaluation)
    results: dict[str, dict[str, CheckResult]] = {}
    for check in CheckResult.objects.filter(project=project, node=node).order_by("created_at"):
        results.setdefault(check.fingerprint, {})[check.key] = check
    return [
        Version(
            snapshot=snapshot,
            environments=sorted(used.get(snapshot.fingerprint, []), key=lambda name: (name != PROD, name)),
            checks=sorted(results.get(snapshot.fingerprint, {}).values(), key=lambda check: check.index),
            evaluations=measured.get(snapshot.fingerprint, []),
        )
        for snapshot in snapshots
    ]


def model_version_get(*, project: Project, node: str, fingerprint: str) -> Snapshot:
    return get_object(Snapshot, project=project, node=node, kind=Snapshot.Kind.MODEL, fingerprint=fingerprint)


def model_training_get(*, project: Project, node: str, fingerprint: str) -> Training:
    return Training(model_version_get(project=project, node=node, fingerprint=fingerprint))


def model_notebook_get(*, project: Project, node: str, fingerprint: str) -> str:
    """The training code of a version, as a notebook."""
    snapshot = model_version_get(project=project, node=node, fingerprint=fingerprint)
    try:
        return notebook_write(node, ModelManifest.model_validate(snapshot.manifest["model"]))
    except DefinitionError as error:
        raise ApplicationError(error.message, code="no_code") from error
