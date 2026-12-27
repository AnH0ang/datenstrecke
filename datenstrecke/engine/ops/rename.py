from typing import Annotated, Any, override

from pydantic import Field

from datenstrecke.engine.ops.base import BaseOp


class Rename(BaseOp):
    rename: Annotated[dict[str, str], Field(min_length=1, description="Old name to new name")]

    @override
    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.rename], {}
