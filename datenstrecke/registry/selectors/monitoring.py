"""A model while it is in use: how the rows that it scores move away, and how good it turns out to be."""

from dataclasses import dataclass
from typing import Any

from datenstrecke.checks.drift import Drift
from datenstrecke.common.utils import get_object
from datenstrecke.drift import ColumnDrift
from datenstrecke.flows.project import Project as Definition
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import Project, branch_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.models import CheckResult, Snapshot
from datenstrecke.runs.selectors.snapshots import snapshot_history
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.snapshots.record import Record


@dataclass(frozen=True)
class Watched:
    """One build of a dataset that has to do with a model."""

    record: Record
    model: str
    version: str
    """Of the model. Empty when the build did not read it."""
    kept: bool
    """Its rows are still there."""

    @property
    def rows(self) -> int:
        """Of an evaluation, the rows that measured the model."""
        return self.record.rows if self.record.judged is None else self.record.judged

    @property
    def columns(self) -> list[ColumnDrift]:
        return self.record.drift(self.model)

    @property
    def averages(self) -> dict[str, float]:
        return self.record.averages if self.version else {}

    @property
    def bounds(self) -> list[dict[str, Any]]:
        """The checks that judged a metric, each with its bounds."""
        own = [result for result in self.record.checks if result.type == "metric" and result.about]
        return [{"metric": result.about, **result.model_dump()} for result in own]


@dataclass(frozen=True)
class WatchedDataset:
    node: str
    builds: list[Watched]
    checked: bool = False
    """A drift check compares its rows with the ones that the model learned from."""
    recorded: bool = False
    """An evaluation of what was said before the truth was known."""


def model_drift_list(*, project: Project, environment: str, node: str) -> list[WatchedDataset]:
    """The datasets that a model scores, and the ones that are compared with its training data."""
    definition = definition_get(project=project, ref=branch_of(environment))
    checked = {
        name
        for name, dataset in definition.datasets.items()
        if any(isinstance(check, Drift) and check.drift.against == node for check in dataset.checks)
    }
    names = [
        name
        for name in definition.datasets
        if name in checked | datasets_read(definition=definition, node=node, kind="table")
    ]
    # What has a check comes first, because there is more to see.
    names.sort(key=lambda name: name not in checked)
    return [
        WatchedDataset(
            name,
            builds_watched(project=project, environment=environment, dataset=name, model=node),
            checked=name in checked,
        )
        for name in names
    ]


def model_quality_list(*, project: Project, environment: str, node: str) -> list[WatchedDataset]:
    """The evaluations of a model, with the metrics of every build."""
    definition = definition_get(project=project, ref=branch_of(environment))
    names = datasets_read(definition=definition, node=node, kind="evaluation")
    recorded = {name for name in names if getattr(definition.transforms[definition.step_of(name)], "recorded", False)}
    # What was said about real rows says more than what is said about the ones that were held out.
    ordered = sorted((name for name in definition.datasets if name in names), key=lambda name: name not in recorded)
    return [
        WatchedDataset(
            name,
            builds_watched(project=project, environment=environment, dataset=name, model=node),
            recorded=name in recorded,
        )
        for name in ordered
    ]


def table_get(*, project: Project, node: str, fingerprint: str) -> Snapshot:
    return get_object(Snapshot, project=project, node=node, kind=Snapshot.Kind.TABLE, fingerprint=fingerprint)


def datasets_read(*, definition: Definition, node: str, kind: str) -> set[str]:
    """What the transforms write that read a model."""
    readers = [name for name, transform in definition.transforms.items() if node in transform.inputs.values()]
    return {output for name in readers for output in definition.outputs(name) if definition.kinds.get(output) == kind}


def builds_watched(*, project: Project, environment: str, dataset: str, model: str) -> list[Watched]:
    """Every build of a dataset that an environment remembers, the newest last."""
    records = store_open(project.folder).history_list(environment, dataset)
    snapshots = snapshot_history(project=project, environment=environment, node=dataset)
    kept = set(snapshots.values_list("fingerprint", flat=True))
    # The store has not always kept a history, and a new branch starts without one.
    others = snapshots.exclude(fingerprint__in=[record.fingerprint for record in records])
    if others:
        versions = dict(
            Snapshot.objects.filter(project=project, node=model, kind=Snapshot.Kind.MODEL).values_list(
                "fingerprint", "manifest__model__version"
            )
        )
        failed = CheckResult.objects.filter(
            project=project, node=dataset, status=CheckResult.Status.FAILED, severity=CheckResult.Severity.ERROR
        )
        stopped = set(failed.values_list("fingerprint", flat=True))
        for snapshot in others:
            manifest = Manifest.model_validate(snapshot.manifest)
            version = versions.get(manifest.parts.inputs.get(model, ""))
            found = {model: version} if version else {}
            records.append(Record.measured(manifest, versions=found, stopped=snapshot.fingerprint in stopped))
        records.sort(key=lambda record: record.built_at)
    return [
        Watched(record, model, record.versions.get(model, ""), kept=record.fingerprint in kept) for record in records
    ]
