import re
from typing import Any

import polars as pl
from pydantic import Field, field_validator

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Columns, Op

TERM = re.compile(r'^\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(FIRST|LAST))?\s*$', re.IGNORECASE)


class Sort(Op):
    sort: Columns = Field(description="Terms such as `spend DESC NULLS LAST`")

    @field_validator("sort", mode="before")
    @classmethod
    def one_term(cls, value: Any) -> Any:
        return [value] if isinstance(value, str) else value

    def terms(self) -> dict[str, Any]:
        parts = [TERM.fullmatch(term).groups() for term in self.sort]  # type: ignore[union-attr]
        return {
            "by": [column for column, _, _ in parts],
            "descending": [(order or "").upper() == "DESC" for _, order, _ in parts],
            "nulls_last": [(nulls or "").upper() == "LAST" for _, _, nulls in parts],
        }

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.sort(**self.terms(), maintain_order=True)

    def export(self, context: Context) -> str:
        return "sort(" + ", ".join(f"{key}={value!r}" for key, value in self.terms().items()) + ")"
