from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ColumnElement, Float, Index, String, Text, UniqueConstraint, cast, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import Big, Fingerprint, JsonDict, JsonList, Moment, Name, Node, needed, owned

if TYPE_CHECKING:
    from datenstrecke.server.db.models.check_result import CheckResult
    from datenstrecke.server.db.models.project import Project
    from datenstrecke.server.db.models.snapshot import Approval
    from datenstrecke.server.db.models.user import User

RunStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
ExecutionStatus = Literal[
    "queued", "running", "waiting", "built", "reused", "kept", "inlined", "failed", "skipped"
]  # fmt: skip
Action = Literal["build", "reuse", "inline", "keep"]
ACTIVE = ("queued", "running")
"""The states of a run that has not ended."""
IDLE = ("kept", "inlined", "skipped", "reused")
"""The states of a step in which nothing was computed."""


class BaseTimed:
    """What starts and finishes."""

    started_at: Mapped[Moment | None]
    finished_at: Mapped[Moment | None]

    @hybrid_property
    def duration(self) -> float | None:
        """In seconds."""
        if self.started_at is None or self.finished_at is None:
            return None
        return (self.finished_at - self.started_at).total_seconds()

    @duration.inplace.expression
    @classmethod
    def duration_sql(cls) -> ColumnElement[float | None]:
        return cast(func.extract("epoch", cls.finished_at - cls.started_at), Float)


class Run(BaseTimed, BaseModel):
    """One execution of a build plan."""

    __tablename__ = "runs_run"

    project_id: Mapped[UUID] = owned("projects_project.id")
    environment: Mapped[Node]
    commit: Mapped[str] = mapped_column(String(40))
    targets: Mapped[JsonList]
    """Datasets, transforms or flows. Empty means every step that is not run only on request."""
    params: Mapped[JsonDict]
    run_date: Mapped[date]
    force: Mapped[bool] = mapped_column(default=False)
    status: Mapped[RunStatus] = mapped_column(String(16), default="queued")
    error: Mapped[str] = mapped_column(String(1000), default="")
    trigger: Mapped[str] = mapped_column(String(64), default="")
    # The largest part of a run by far, and only a worker needs it.
    plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), deferred=True)
    created_by_id: Mapped[UUID] = needed("users_user.id", index=True)

    project: Mapped[Project] = relationship(lazy="raise")
    created_by: Mapped[User] = relationship(lazy="raise")
    nodes: Mapped[list[NodeExecution]] = relationship(
        order_by="NodeExecution.position", back_populates="run", passive_deletes=True, lazy="raise"
    )
    checks: Mapped[list[CheckResult]] = relationship(viewonly=True, lazy="raise")
    approvals: Mapped[list[Approval]] = relationship(viewonly=True, lazy="raise")

    @property
    def starter(self) -> str:
        return self.created_by.label


Index("run_newest", Run.project_id, Run.environment, Run.created_at.desc(), Run.id.desc())


class NodeExecution(BaseTimed, BaseModel):
    """One step in one run: a transform with the datasets it writes, or a dataset that is read."""

    __tablename__ = "runs_nodeexecution"
    __table_args__ = (
        UniqueConstraint("run_id", "node", name="execution_node"),
        CheckConstraint("attempts >= 0", name="attempts_positive"),
    )

    run_id: Mapped[UUID] = owned("runs_run.id")
    node: Mapped[Node]
    type: Mapped[str] = mapped_column(String(32))
    outputs: Mapped[JsonList]
    """The datasets of the step."""
    position: Mapped[int]
    action: Mapped[Action] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(1000), default="")
    fingerprint: Mapped[Fingerprint] = mapped_column(default="")
    needs: Mapped[JsonList]
    pool: Mapped[Name] = mapped_column(default="default")
    status: Mapped[ExecutionStatus] = mapped_column(String(16), default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    rows: Mapped[Big | None]
    peak_memory: Mapped[Big | None]
    error: Mapped[str] = mapped_column(Text, default="")

    run: Mapped[Run] = relationship(back_populates="nodes", lazy="raise")


Index(
    "execution_newest",
    NodeExecution.node,
    NodeExecution.created_at.desc(),
    postgresql_where=NodeExecution.status.not_in(IDLE),
)
Index("execution_fingerprint", NodeExecution.fingerprint)
