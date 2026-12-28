from datetime import date, datetime
from typing import Any, Self

from pydantic import Field

from datenstrecke.engine.connections.pages import BasePages
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec, unset


class Request(BaseSpec):
    """What to ask a web service for, and where the rows are in its answer."""

    path: str = Field(default="", description="What comes after the address of the connection, such as orders")
    params: dict[str, Any] = Field(
        default={}, description="Parameters behind the ?, such as since: ${run.date}. A list sends one several times"
    )
    rows: str = Field(default="", description="Where the rows are in JSON, such as data.items. Empty: the whole answer")
    pages: BasePages | None = Field(
        default=None, exclude_if=unset, description="How to get at the next page. Empty: one answer holds everything"
    )

    def filled(self, context: Context) -> Self:
        params = {name: sent(value) for name, value in context.resolve(self.params).items()}
        return self.model_copy(update={"path": context.text(self.path), "params": params})


def sent(value: Any) -> Any:
    """A date as it is written in JSON."""
    if isinstance(value, list):
        return [sent(item) for item in value]
    return value.isoformat() if isinstance(value, date | datetime) else value
