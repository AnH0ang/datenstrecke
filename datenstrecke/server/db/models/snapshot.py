from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy import BigInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.engine.learning.metrics import metrics_sort
from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import (
    Big,
    Commit,
    Fingerprint,
    JsonDict,
    LongText,
    Moment,
    Node,
    needed,
    owned,
    remembered,
)

if TYPE_CHECKING:
    from datenstrecke.server.db.models.model_card import ModelNote
    from datenstrecke.server.db.models.run import Run
    from datenstrecke.server.db.models.user import User

SnapshotKind = Literal["table", "model", "evaluation"]
ApprovalStatus = Literal["waiting", "approved", "rejected", "expired"]


class Snapshot(BaseModel):
    """One immutable build of a dataset. The rows are in the store, this is what lists need."""

    __tablename__ = "runs_snapshot"
    __table_args__ = (UniqueConstraint("project_id", "node", "fingerprint", name="snapshot_key"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    node: Mapped[Node]
    fingerprint: Mapped[Fingerprint]
    kind: Mapped[SnapshotKind] = mapped_column(String(16))
    rows: Mapped[Big | None]
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    commit: Mapped[Commit]
    environment: Mapped[Node]
    """Where it was built first."""
    run_id: Mapped[UUID | None] = remembered("runs_run.id", index=True)
    built_at: Mapped[Moment]
    summary: Mapped[JsonDict]
    """The part of the manifest that lists show, from `summary_of`."""
    # Statistics and reports take megabytes, and only the page of one dataset shows them.
    manifest: Mapped[JsonDict] = mapped_column(deferred=True)

    note: Mapped[ModelNote | None] = relationship(lazy="raise", passive_deletes=True)

    @property
    def duration(self) -> float:
        return self.summary["duration"]

    @property
    def metrics(self) -> dict[str, float]:
        """The main metric first."""
        return metrics_sort(self.summary["metrics"], self.summary["metric"])


def summary_of(manifest: dict[str, Any]) -> dict[str, Any]:
    """The migration `0001` does the same in SQL."""
    model, output, report = (manifest.get(name) or {} for name in ("model", "output", "report"))
    return {
        "duration": manifest.get("duration") or 0,
        "columns": [column["name"] for column in output.get("columns", [])],
        "metrics": manifest.get("metrics") or {},
        "metric": model.get("metric") or "",
        "version": model.get("version") or "",
        "minimized": report.get("minimized"),
        "inputs": (manifest.get("parts") or {}).get("inputs") or {},
    }


class Pointer(BaseModel):
    """The current snapshot of a dataset in one environment."""

    __tablename__ = "runs_pointer"
    __table_args__ = (UniqueConstraint("project_id", "environment", "node", name="pointer_key"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    environment: Mapped[Node]
    node: Mapped[Node]
    fingerprint: Mapped[Fingerprint]
    snapshot_id: Mapped[UUID] = needed("runs_snapshot.id", index=True)
    moved_by_id: Mapped[UUID | None] = remembered("users_user.id")

    snapshot: Mapped[Snapshot] = relationship(lazy="raise")


class Approval(BaseModel):
    """A snapshot of a dataset that waits for a person."""

    __tablename__ = "runs_approval"
    __table_args__ = (UniqueConstraint("run_id", "node", name="approval_node"),)

    run_id: Mapped[UUID] = owned("runs_run.id")
    node: Mapped[Node]
    fingerprint: Mapped[Fingerprint]
    status: Mapped[ApprovalStatus] = mapped_column(String(16), default="waiting")
    comment: Mapped[LongText]
    decided_by_id: Mapped[UUID | None] = needed("users_user.id")
    decided_at: Mapped[Moment | None]

    run: Mapped[Run] = relationship(viewonly=True, lazy="raise")
    decided_by: Mapped[User | None] = relationship(lazy="raise")

    @property
    def approved(self) -> bool:
        return self.status == "approved"

    @property
    def decider(self) -> str:
        return self.decided_by.label if self.decided_by else ""
