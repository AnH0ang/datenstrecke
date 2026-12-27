from typing import Literal

from pydantic import Field

from datenstrecke.engine.connections.files import BaseFileConnection


class Local(BaseFileConnection):
    """A directory visible to the workers."""

    type: Literal["local"] = "local"
    root: str = Field(description="The directory")

    def base(self) -> str:
        return self.root
