from uuid import UUID

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import Name, owned


class TriggerState(BaseModel):
    """Whether a trigger is paused. Its schedule is in the manifest."""

    __tablename__ = "runs_triggerstate"
    __table_args__ = (UniqueConstraint("project_id", "name", name="trigger_state_name"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    name: Mapped[Name]
    paused: Mapped[bool] = mapped_column(default=False)
