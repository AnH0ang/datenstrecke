from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.engine.project import Project as Definition
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.transforms.base_train import BaseTrain
from datenstrecke.engine.transforms.ports import DATA
from datenstrecke.engine.transforms.train_forecast import TrainForecast
from datenstrecke.flows.selectors import lineage_get
from datenstrecke.projects.models import Project, branch_of
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.runs.models import CheckResult, Snapshot
from datenstrecke.runs.selectors.checks import check_history
from datenstrecke.runs.selectors.nodes import NodeState, node_state_list
from datenstrecke.runs.selectors.snapshots import snapshot_history


@dataclass(frozen=True)
class DatasetDetail:
    """One dataset: its current snapshot with statistics, its history, its checks and its lineage."""

    state: NodeState
    columns: Sequence[Any]
    described: dict[str, str]
    """Descriptions of columns."""
    history: list[Snapshot]
    check_history: list[CheckResult]
    upstream: list[str]
    downstream: list[str]
    place: dict[str, Any] | None
    """Where an external dataset lives."""
    target: str
    """The label column of a model that is trained on it, directly or further down."""
    report: dict[str, Any] | None


def dataset_get(*, project: Project, environment: str, node: str) -> DatasetDetail:
    definition = definition_get(project=project, ref=branch_of(environment))
    states = node_state_list(project=project, environment=environment, definition=definition)
    state = next((item for item in states if item.node == node and item.role == "dataset"), None)
    if state is None:
        raise NotFoundError
    manifest = Manifest.model_validate(state.snapshot.manifest) if state.snapshot else None
    dataset, lineage = definition.datasets[node], lineage_get(definition=definition, node=node)
    place = {
        "connection": dataset.connection,
        "target": dataset.path or dataset.table or (dataset.request.path if dataset.request else "query"),
        "mode": dataset.mode,
        "written": node in definition.origins,
    }
    return DatasetDetail(
        state=state,
        columns=manifest.output.columns if manifest and manifest.output else [],
        described=dataset.columns,
        history=list(snapshot_history(project=project, environment=environment, node=node)[:50]),
        check_history=list(check_history(project=project, environment=environment, node=node)),
        upstream=lineage["upstream"],
        downstream=lineage["downstream"],
        place=place if dataset.external else None,
        target=target_find(definition=definition, datasets=[node, *lineage["downstream"]]),
        report=manifest.report.model_dump() if manifest and manifest.report else None,
    )


def target_find(*, definition: Definition, datasets: list[str]) -> str:
    """The label column of the first model that is trained on one of the datasets."""
    trained = (item for item in definition.transforms.values() if isinstance(item, BaseTrain | TrainForecast))
    return next((item.target for item in trained if item.inputs.get(DATA) in datasets), "")
