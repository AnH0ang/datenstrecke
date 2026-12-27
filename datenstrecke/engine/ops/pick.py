from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.fields import Column, Columns

SELECTORS = {"number": "numeric", "text": "string", "time": "temporal", "boolean": "boolean"}


class Pick(BaseSpec):
    """Columns by what they are, so that an op also reaches the ones that are added later."""

    type: Literal["number", "text", "time", "boolean"] | None = None
    name: str | None = Field(default=None, description="A pattern that is found in the name, such as ^price_")
    except_: list[Column] = Field(default=[], alias="except", description="Columns to leave out all the same")

    def selector(self, pl: Any) -> Any:
        found = getattr(pl.selectors, SELECTORS[self.type] if self.type else "all")()
        if self.name:
            found = found & pl.selectors.matches(self.name)
        return found - pl.selectors.by_name(self.except_, require_all=False) if self.except_ else found


type Chosen = Columns | Pick
"""Columns by their names, or by what they are."""
