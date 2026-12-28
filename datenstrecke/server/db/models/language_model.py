from uuid import UUID

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import JsonDict, Moment, Name, Problem, Secrets, owned


class LanguageModel(BaseModel):
    """A model that a project connects itself, and that the assistant talks to.

    It is no `Connection`, because the secrets of connections are handed to the Python code of the project.
    """

    __tablename__ = "assistant_languagemodel"
    __table_args__ = (UniqueConstraint("project_id", "name", name="language_model_name"),)

    project_id: Mapped[UUID] = owned("projects_project.id")
    name: Mapped[Name]
    type: Mapped[str] = mapped_column(String(32))
    config: Mapped[JsonDict]
    secrets: Mapped[Secrets]
    sees_rows: Mapped[bool] = mapped_column(default=False)
    """Whether rows and single values may be sent to it, or only names and types."""
    tested_at: Mapped[Moment | None]
    test_error: Mapped[Problem]

    @property
    def secret_names(self) -> list[str]:
        """The secrets that are set. Their values can never be read back."""
        return sorted(self.secrets)
