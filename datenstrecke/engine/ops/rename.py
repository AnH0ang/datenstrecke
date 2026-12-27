from typing import Annotated, Any

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp


class Rename(BaseOp):
    rename: Annotated[dict[str, str], Field(min_length=1, description="Old name to new name")]

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.rename], {}
