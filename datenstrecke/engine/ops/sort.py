import re
from typing import Any

from pydantic import Field, field_validator

from datenstrecke.engine.ops.base import BaseOp, Columns


class Sort(BaseOp):
    sort: Columns = Field(description="Terms such as `spend DESC NULLS LAST`")

    @field_validator("sort", mode="before")
    @classmethod
    def one_term(cls, value: Any) -> Any:
        return [value] if isinstance(value, str) else value

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        pattern = r'\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(FIRST|LAST))?\s*'
        terms = [re.findall(f"^{pattern}$", term, re.IGNORECASE)[0] for term in self.sort]
        return [[column for column, _, _ in terms]], {
            "descending": [order.upper() == "DESC" for _, order, _ in terms],
            "nulls_last": [nulls.upper() == "LAST" for _, _, nulls in terms],
            "maintain_order": True,
        }
