from typing import Any, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit


class Address(BaseSpec):
    column: Column
    parts: list[Literal["scheme", "host", "port", "path", "query", "fragment"]] = Field(
        default=[], description="A new column for each"
    )
    params: list[str] = Field(
        default=[], description="Parameters behind the question mark, such as utm_source. A new column for each"
    )
    prefix: str | None = Field(default=None, description="How the new names start. Without it, with the old name and _")

    @model_validator(mode="after")
    def something(self) -> Self:
        if not self.parts and not self.params:
            raise ValueError("Name at least one part or one parameter")
        return self


class UrlParts(BaseBuiltOp):
    url_parts: Address = Field(description="Takes the host, the path and the parameters of a web address")

    def build(self, kit: Kit) -> Any:
        spec, url = self.url_parts, kit.pl.col(self.url_parts.column)
        prefix = f"{spec.column}_" if spec.prefix is None else spec.prefix
        parts = [kit.ds.url_part(url, part).alias(f"{prefix}{part}") for part in spec.parts]
        params = [kit.ds.url_param(url, name).alias(f"{prefix}{name}") for name in spec.params]
        return kit.lf.with_columns(*parts, *params)
