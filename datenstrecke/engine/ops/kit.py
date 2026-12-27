from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import polars

from datenstrecke.engine import functions
from datenstrecke.engine.code import Code
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.pick import Chosen, Pick
from datenstrecke.engine.sql import expression_check


@dataclass(frozen=True)
class Kit:
    """What an op is built with: the real things, or stand-ins that write the same calls down as code."""

    lf: Any
    """The frame that the op works on."""
    inputs: Mapping[str, Any]
    """The inputs of the transform, by port."""
    context: Context
    pl: Any = polars
    ds: Any = functions
    """The functions that the package adds to Polars."""

    @classmethod
    def written(cls, ports: Iterable[str], context: Context) -> "Kit":
        return cls(Code("lf"), {port: Code(port) for port in ports}, context, Code("pl"), Code("ds"))

    def sql(self, expression: str) -> Any:
        """A Polars SQL expression, which comes from the user."""
        return self.pl.sql_expr(expression_check(expression))

    def names(self, chosen: Chosen) -> Any:
        """Columns for a method of a frame."""
        return chosen.selector(self.pl) if isinstance(chosen, Pick) else chosen

    def each(self, chosen: Chosen) -> Any:
        """Columns as one expression, which stands for every one of them."""
        return self.names(chosen) if isinstance(chosen, Pick) else self.pl.col(chosen)
