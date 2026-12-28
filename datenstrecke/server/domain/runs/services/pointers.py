"""Which snapshot of each dataset is the current one of an environment."""

from litestar.concurrency import sync_to_thread
from sqlalchemy import insert, literal, select
from sqlalchemy.dialects.postgresql import insert as upsert

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.access.audit import entry_make
from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.integrations.mlflow import model_alias_set
from datenstrecke.server.lib.service import BaseService


class PointerService(BaseService[m.Pointer], model=m.Pointer):
    async def fingerprints(self, project: m.Project, environment: str) -> dict[str, str]:
        """Dataset to the fingerprint of its current snapshot."""
        rows = await self.session.execute(
            select(m.Pointer.node, m.Pointer.fingerprint).where(
                m.Pointer.project_id == project.id, m.Pointer.environment == environment
            )
        )
        return {row.node: row.fingerprint for row in rows}

    async def move(self, project: m.Project, environment: str, snapshot: m.Snapshot, actor: m.User) -> None:
        """Make a snapshot the current one of its dataset."""
        before = await self.get_one_or_none(project_id=project.id, environment=environment, node=snapshot.node)
        if before and before.snapshot_id == snapshot.id:
            return
        values = {"fingerprint": snapshot.fingerprint, "snapshot_id": snapshot.id, "moved_by_id": actor.id}
        # Two workers can write at once, so the database decides who comes last.
        await self.session.execute(
            upsert(m.Pointer)
            .values(project_id=project.id, environment=environment, node=snapshot.node, **values)
            .on_conflict_do_update(constraint="pointer_key", set_={**values, "updated_at": now()})
            .execution_options(synchronize_session=False)
        )
        self.session.add(
            entry_make(
                Principal(user=actor, grants=[]),
                "pointer_move",
                project=project.slug,
                environment=environment,
                target=f"{snapshot.node}@{snapshot.fingerprint}",
            )
        )
        await self.session.flush()
        if snapshot.kind == "model":
            node, version = snapshot.node, snapshot.summary["version"]
            self.session.after_commit(
                lambda: sync_to_thread(
                    model_alias_set, project=project.slug, node=node, environment=environment, version=version
                )
            )

    async def copy(self, project: m.Project, *, source: str, target: str) -> None:
        """A new environment starts with what its origin points at. No data is copied."""
        pointer = m.Pointer.__table__.c
        origin = select(pointer.project_id, literal(target), pointer.node, pointer.fingerprint, pointer.snapshot_id)
        origin = origin.where(pointer.project_id == project.id, pointer.environment == m.environment_of(source))
        # Whatever is left of an earlier environment with this name gives way.
        await self.delete_where(project_id=project.id, environment=target)
        await self.session.execute(
            insert(m.Pointer).from_select(["project_id", "environment", "node", "fingerprint", "snapshot_id"], origin)
        )
