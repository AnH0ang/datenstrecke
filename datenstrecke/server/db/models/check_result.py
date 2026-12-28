from typing import Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import Fingerprint, Node, Problem, owned, remembered

Severity = Literal["error", "warn"]
CheckStatus = Literal["passed", "failed", "waiting"]


class CheckResult(BaseModel):
    """The result of one check on one snapshot of a dataset in one run."""

    __tablename__ = "runs_checkresult"
    __table_args__ = (CheckConstraint("index >= 0", name="index_positive"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    environment: Mapped[Node]
    node: Mapped[Node]
    fingerprint: Mapped[Fingerprint]
    run_id: Mapped[UUID | None] = remembered("runs_run.id", index=True)
    key: Mapped[str] = mapped_column(String(32))
    index: Mapped[int]
    type: Mapped[str] = mapped_column(String(32))
    label: Mapped[str] = mapped_column(String(500))
    severity: Mapped[Severity] = mapped_column(String(8))
    status: Mapped[CheckStatus] = mapped_column(String(8))
    detail: Mapped[Problem]
    value: Mapped[float | None]

    @property
    def blocks(self) -> bool:
        """Whether the pointer stays where it is because of this result."""
        return self.status == "failed" and self.severity == "error"


Index(
    "check_newest",
    CheckResult.project_id,
    CheckResult.environment,
    CheckResult.node,
    CheckResult.created_at.desc(),
)
Index("check_history", CheckResult.project_id, CheckResult.environment, CheckResult.created_at)
