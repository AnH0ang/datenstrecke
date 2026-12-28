from sqlalchemy import or_, select, true

from datenstrecke.engine.project import Project as Definition
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.transforms.base_train import BaseTrain
from datenstrecke.engine.transforms.ports import DATA
from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.explorations.schemas import Column
from datenstrecke.server.domain.flows.queries import lineage_get
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.domain.runs.queries.checks import check_history
from datenstrecke.server.domain.runs.queries.nodes import node_states
from datenstrecke.server.domain.runs.schemas import Dataset, Place, Snapshot
from datenstrecke.server.lib.exceptions import NotFoundError


async def manifest_current(session: Session, project: m.Project, environment: str, node: str) -> Manifest | None:
    """What is known about the current snapshot of a dataset."""
    found = await session.scalar(
        select(m.Snapshot.manifest)
        .join(m.Pointer, m.Pointer.snapshot_id == m.Snapshot.id)
        .where(m.Pointer.project_id == project.id, m.Pointer.environment == environment, m.Pointer.node == node)
    )
    return Manifest.model_validate(found) if found else None


async def snapshot_history(session: Session, project: m.Project, environment: str, node: str) -> list[Snapshot]:
    """The last snapshots that an environment built or pointed at, newest first."""
    # Looked up for each snapshot. As a condition, Postgres would read everything that the environment ever did.
    used = (
        select(m.NodeExecution.id)
        .join(m.Run, m.Run.id == m.NodeExecution.run_id)
        .where(
            m.NodeExecution.fingerprint == m.Snapshot.fingerprint,
            m.NodeExecution.outputs.contains([node]),
            m.Run.project_id == project.id,
            m.Run.environment == environment,
        )
        .limit(1)
        .lateral()
    )
    current = select(m.Pointer.snapshot_id).where(
        m.Pointer.project_id == project.id, m.Pointer.environment == environment, m.Pointer.node == node
    )
    found = await session.scalars(
        select(m.Snapshot)
        .outerjoin(used, true())
        .where(
            m.Snapshot.project_id == project.id,
            m.Snapshot.node == node,
            or_(used.c.id.is_not(None), m.Snapshot.id == current.scalar_subquery()),
        )
        .order_by(m.Snapshot.built_at.desc())
        .limit(50)
    )
    return [Snapshot.of(snapshot) for snapshot in found]


async def dataset_read(session: Session, project: m.Project, environment: str, node: str) -> Dataset:
    definition = await definition_get(project, m.branch_of(environment))
    if node not in definition.datasets:
        raise NotFoundError
    states = await node_states(session, project, environment, definition)
    manifest = await manifest_current(session, project, environment, node)
    dataset, (upstream, downstream) = definition.datasets[node], lineage_get(definition, node)
    place = Place(
        connection=dataset.connection or "",
        target=dataset.path or dataset.table or "query",
        mode=dataset.mode,
        written=node in definition.origins,
    )
    return Dataset(
        state=next(state for state in states if state.node == node and state.role == "dataset"),
        columns=[Column.of(column) for column in manifest.output.columns] if manifest and manifest.output else [],
        described=dataset.columns,
        history=await snapshot_history(session, project, environment, node),
        check_history=await check_history(session, project, environment, node=node),
        upstream=upstream,
        downstream=downstream,
        place=place if dataset.external else None,
        target=target_find(definition, [node, *downstream]),
        report=manifest.report.model_dump() if manifest and manifest.report else None,
    )


def target_find(definition: Definition, datasets: list[str]) -> str:
    """The label column of the first model that is trained on one of the datasets."""
    trained = (item for item in definition.transforms.values() if isinstance(item, BaseTrain))
    return next((item.target for item in trained if item.inputs.get(DATA) in datasets), "")
