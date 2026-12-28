from datetime import datetime, timedelta

import structlog
from litestar.concurrency import sync_to_thread
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.integrations import temporal
from datenstrecke.server.integrations.store import store_open
from datenstrecke.server.lib.service import BaseService

logger = structlog.get_logger(__name__)


class SnapshotService(BaseService[m.Snapshot], model=m.Snapshot):
    """What builds left in the store, as rows that lists can read."""

    async def record(self, run: m.Run, datasets: list[str], fingerprint: str) -> list[m.Snapshot]:
        """The snapshots of one step."""
        store, found = store_open(run.project.slug), []
        for dataset in datasets:
            manifest = await sync_to_thread(store.manifest_get, dataset, fingerprint)
            if manifest is None:
                continue
            written = manifest.model_dump(mode="json")
            values = {
                "kind": manifest.kind,
                "rows": manifest.rows,
                "size": manifest.output.size if manifest.output else 0,
                "built_at": manifest.created_at,
                "summary": m.summary_of(written),
                "manifest": written,
            }
            first = {"commit": run.commit, "environment": run.environment, "run_id": run.id}
            # Two runs can record the same snapshot at once. Where it was built first stays as it is.
            snapshot = await self.session.scalar(
                insert(m.Snapshot)
                .values(project_id=run.project_id, node=dataset, fingerprint=fingerprint, **values, **first)
                .on_conflict_do_update(constraint="snapshot_key", set_={**values, "updated_at": now()})
                .returning(m.Snapshot),
                execution_options={"populate_existing": True},
            )
            assert snapshot
            found.append(snapshot)
        return found

    async def collect(self, project: m.Project, at: datetime | None = None) -> int:
        """Delete snapshots that no pointer, no active run and no retention rule needs."""
        border = (at or now()) - timedelta(days=project.keep_days)
        rank = (
            func.row_number()
            .over(partition_by=(m.Snapshot.node, m.Snapshot.environment), order_by=m.Snapshot.built_at.desc())
            .label("rank")
        )
        ranked = (
            select(m.Snapshot.id, m.Snapshot.node, m.Snapshot.fingerprint, m.Snapshot.built_at, rank)
            .where(m.Snapshot.project_id == project.id)
            .subquery()
        )
        old = await self.session.execute(
            select(ranked)
            .where(ranked.c.rank > project.keep_snapshots, ranked.c.built_at <= border)
            .where(ranked.c.id.not_in(select(m.Pointer.snapshot_id).where(m.Pointer.project_id == project.id)))
        )
        in_use = await self.in_use(project)
        unused = [row for row in old if (row.node, row.fingerprint) not in in_use]
        if not unused:
            return 0
        await self.session.execute(delete(m.Snapshot).where(m.Snapshot.id.in_([row.id for row in unused])))
        store = store_open(project.slug)

        async def clean() -> None:
            for row in unused:
                await sync_to_thread(store.delete, store.folder(row.node, row.fingerprint))
            logger.info("snapshots deleted", project=project.slug, deleted=len(unused))

        self.session.after_commit(clean)
        return len(unused)

    async def in_use(self, project: m.Project) -> set[tuple[str, str]]:
        """Datasets with the fingerprints that something reads that is going on."""
        active = await self.session.execute(
            select(m.NodeExecution.outputs, m.NodeExecution.fingerprint)
            .join(m.Run, m.Run.id == m.NodeExecution.run_id)
            .where(m.Run.project_id == project.id, m.Run.status.in_(m.ACTIVE))
        )
        found = {(dataset, fingerprint) for outputs, fingerprint in active for dataset in outputs}
        # A model reads its training data again for drift checks.
        trained = await self.session.scalars(
            select(m.Snapshot.manifest["model"]["trained_on"].astext)
            .join(m.Pointer, m.Pointer.snapshot_id == m.Snapshot.id)
            .where(m.Pointer.project_id == project.id, m.Snapshot.kind == "model")
        )
        for name in trained:
            dataset, _, fingerprint = name.partition("@")
            found.add((dataset, fingerprint))
        return found


async def retention_schedule() -> None:
    await temporal.schedule_set(
        "retention", workflow="retention", args=[], cron="17 3 * * *", timezone="UTC", paused=False
    )
