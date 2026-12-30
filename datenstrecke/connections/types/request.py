import json
from datetime import date, datetime
from typing import Any, Literal, Self

import httpx
from pydantic import Field, model_validator

from datenstrecke.connections.types.pages import BasePages
from datenstrecke.connections.types.pages.base import Params
from datenstrecke.connections.types.tree import tree_put
from datenstrecke.core.expressions import Context
from datenstrecke.core.family import BaseSpec, unset


class Request(BaseSpec):
    """What to ask a web service for, and where the rows are in its answer."""

    method: Literal["GET", "POST"] = Field(
        default="GET",
        exclude_if=lambda method: method == "GET",
        description="POST sends a body, as a search or GraphQL wants it",
    )
    path: str = Field(default="", description="What comes after the address of the connection, such as orders")
    params: dict[str, Any] = Field(
        default={}, description="Parameters behind the ?, such as since: ${run.date}. A list sends one several times"
    )
    body: dict[str, Any] = Field(
        default={}, exclude_if=unset, description="For POST: the values to send, such as filter: {since: ${run.date}}"
    )
    encoding: Literal["json", "form"] = Field(
        default="json",
        exclude_if=lambda encoding: encoding == "json",
        description="For POST: whether the body is JSON, or a form as a web page sends it",
    )
    read_only: bool = Field(
        default=False,
        exclude_if=lambda only: not only,
        description="For POST: true says that it changes nothing in the service, so a build may try it several times",
    )
    rows: str = Field(default="", description="Where the rows are in JSON, such as data.items. Empty: the whole answer")
    pages: BasePages | None = Field(
        default=None, exclude_if=unset, description="How to get at the next page. Empty: one answer holds everything"
    )

    @model_validator(mode="after")
    def body_of_a_post(self) -> Self:
        if self.method == "GET":
            given = [
                name for name in ("body", "encoding", "read_only") if getattr(self, name) not in ({}, "json", False)
            ]
            if given:
                raise ValueError(f"{given[0]} needs method: POST")
            if self.pages and self.pages.in_body:
                raise ValueError("Only a POST has a body for the parameter of the next page")
        if self.encoding == "form" and any(isinstance(value, dict) for value in self.body.values()):
            raise ValueError("A form holds plain values and lists. What is nested needs encoding: json")
        return self

    @property
    def repeatable(self) -> bool:
        """Whether a build may send it again after a failure, because it changes nothing."""
        return self.method == "GET" or self.read_only

    def filled(self, context: Context) -> Self:
        filled = {
            "path": context.text(self.path),
            "params": sent(context.resolve(self.params)),
            "body": sent(context.resolve(self.body)),
        }
        return self.model_copy(update=filled)

    def content(self, more: Params) -> bytes:
        """The body, with the parameters of a page in it."""
        if self.encoding == "form":
            values = {name: value for name, value in {**self.body, **more}.items() if value is not None}
            return str(httpx.QueryParams(values)).encode()
        body = self.body
        for path, value in more.items():
            body = tree_put(body, path, value)
        return json.dumps(body).encode()


def sent(value: Any) -> Any:
    """A date as it is written in JSON."""
    if isinstance(value, dict):
        return {name: sent(item) for name, item in value.items()}
    if isinstance(value, list):
        return [sent(item) for item in value]
    return value.isoformat() if isinstance(value, date | datetime) else value
