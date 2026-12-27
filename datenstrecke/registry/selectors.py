from dataclasses import dataclass

from datenstrecke.common.utils import get_object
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


def model_version_list(*, project: Project, node: str) -> list[Version]:
    built = Snapshot.objects.filter(project=project).select_related("run").order_by("-built_at")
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
