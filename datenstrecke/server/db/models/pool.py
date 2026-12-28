from sqlalchemy.orm import Mapped, mapped_column

from datenstrecke.server.db.base import BaseModel
from datenstrecke.server.db.types import Label, Name


class Pool(BaseModel):
    """A named group of workers that transforms can be routed to."""

    __tablename__ = "runs_pool"

    name: Mapped[Name] = mapped_column(unique=True)
    description: Mapped[Label]
