from typing import Annotated, Any, override

from pydantic import Field

from datenstrecke.engine.dtypes import TypeName, type_parse
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.base import BaseOp


class Cast(BaseOp):
    cast: Annotated[dict[str, TypeName], Field(min_length=1, description="Column to Polars type")]

    @override
    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [{column: type_parse(name) for column, name in self.cast.items()}], {}

    @override
    def export(self, context: Context) -> str:
        return "cast({" + ", ".join(f"{column!r}: pl.{name}" for column, name in self.cast.items()) + "})"
