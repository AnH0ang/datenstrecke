from typing import ClassVar, Literal, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.transforms.base import BaseLazyTransform
from datenstrecke.engine.transforms.ports import DATA, Port


class Sql(BaseLazyTransform):
    """Transforms data with one Polars SQL statement. Every input is a table, named by its port."""

    takes: ClassVar[dict[str, Port]] = {}
    more: ClassVar[Port | None] = Port(required=False)
    blamed: ClassVar[str] = "query"

    type: Literal["sql"] = "sql"
    query: str = Field(description="One Polars SQL statement")

    @override
    def problems(self) -> list[tuple[str, str]]:
        return [] if self.inputs else [("inputs", "Name at least one input. Its port is the table name in the query")]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        tables = pl.SQLContext({port: inputs[port] for port in self.inputs})
        return {DATA: tables.execute(context.render(self.query), eager=False)}

    @override
    def body(self, context: Context) -> list[str]:
        query = context.render(self.query).strip().replace('"""', '\\"\\"\\"')
        lines = [f"        {line}" for line in query.splitlines()]
        tables = ", ".join(f"{port!r}: {port}" for port in self.inputs)
        return ['    query = """', *lines, '    """', f"    return pl.SQLContext({{{tables}}}).execute(query)"]
