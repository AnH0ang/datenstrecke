from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from django.db.models import F

from datenstrecke.common.utils import get_object
from datenstrecke.engine.learning.metrics import MINIMIZED, metrics_sort
from datenstrecke.projects.models import PROD, Project
from datenstrecke.registry.models import ModelNote
from datenstrecke.runs.models import CheckResult, Pointer, Snapshot


@dataclass(frozen=True)
class Evaluation:
    """One measurement of a version. Its report is large, so it is read on its own."""

    node: str
    fingerprint: str
    built_at: datetime
    metrics: dict[str, float]
    minimized: list[str]
    recorded: bool
    """It measured predictions that had been made before the truth was known, not rows that were held out."""


@dataclass(frozen=True)
class Version:
    """One version of a model, with the environments that use it."""

    snapshot: Snapshot
    environments: list[str]
    checks: list[CheckResult]
    evaluations: Sequence[Evaluation]
    note: ModelNote | None = None
    report: dict[str, Any] = field(default_factory=dict)

    @property
    def importance(self) -> list[list[str | float]]:
        return self.report.get("importance", [])

    @property
    def learning(self) -> list[dict[str, Any]]:
        return self.report.get("learning", [])

    @property
    def trees(self) -> int:
        return self.report.get("trees", 0)

    @property
    def warnings(self) -> list[dict[str, str]]:
        return self.report.get("warnings", [])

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

    @property
    def inputs(self) -> list[dict[str, Any]]:
        """The features as a form needs them. An older version knows only their types."""
        model = self.snapshot.manifest["model"]
        if model.get("inputs"):
            return model["inputs"]
        unknown = {"typical": None, "min": None, "max": None, "choices": []}
        return [{"name": name, "type": kind, **unknown} for name, kind in model.get("schema_", {}).items()]

    @property
    def classes(self) -> list[str]:
        return [str(name) for name in self.snapshot.manifest["model"].get("classes", [])]

    @property
    def text(self) -> str:
        return self.note.text if self.note else ""

    @property
    def tags(self) -> list[str]:
        return self.note.tags if self.note else []


def model_version_list(*, project: Project, node: str) -> list[Version]:
    built = Snapshot.objects.filter(project=project).order_by("-built_at")
    snapshots = list(built.filter(node=node, kind=Snapshot.Kind.MODEL).select_related("note"))
    pointers = Pointer.objects.filter(project=project, node=node)
    used: dict[str, list[str]] = {}
    for pointer in pointers:
        used.setdefault(pointer.fingerprint, []).append(pointer.environment)
    # Everything but the reports, which are many times larger than all the rest.
    evaluations = built.filter(kind=Snapshot.Kind.EVALUATION).values_list(
        "node",
        "fingerprint",
        "built_at",
        F("manifest__metrics"),
        F("manifest__report__minimized"),
        F("manifest__report__recorded"),
        F("manifest__parts__inputs"),
    )
    measured: dict[str, list[Evaluation]] = {}
    for name, own, built_at, metrics, minimized, recorded, inputs in evaluations:
        # An evaluation from before this was recorded has the usual metrics only.
        less = [item for item in metrics if item in MINIMIZED] if minimized is None else minimized
        for fingerprint in inputs.values():
            found = Evaluation(name, own, built_at, metrics_sort(metrics), less, bool(recorded))
            measured.setdefault(fingerprint, []).append(found)
    results: dict[str, dict[str, CheckResult]] = {}
    for check in CheckResult.objects.filter(project=project, node=node).order_by("created_at"):
        results.setdefault(check.fingerprint, {})[check.key] = check
    return [
        Version(
            snapshot=snapshot,
            environments=sorted(used.get(snapshot.fingerprint, []), key=lambda name: (name != PROD, name)),
            checks=sorted(results.get(snapshot.fingerprint, {}).values(), key=lambda check: check.index),
            evaluations=measured.get(snapshot.fingerprint, []),
            note=getattr(snapshot, "note", None),
            report=snapshot.manifest.get("report") or {},
        )
        for snapshot in snapshots
    ]


def model_version_get(*, project: Project, node: str, fingerprint: str) -> Snapshot:
    return get_object(Snapshot, project=project, node=node, kind=Snapshot.Kind.MODEL, fingerprint=fingerprint)


def evaluation_get(*, project: Project, node: str, fingerprint: str) -> Snapshot:
    return get_object(Snapshot, project=project, node=node, kind=Snapshot.Kind.EVALUATION, fingerprint=fingerprint)
