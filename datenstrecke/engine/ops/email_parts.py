from typing import Any

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit

ADDRESS = r"^\s*([^@\s]+)@([^@\s]+\.[^@\s.]+)\s*$"


class Mailbox(BaseSpec):
    column: Column
    prefix: str | None = Field(default=None, description="How the new names start. Without it, with the old name and _")


class EmailParts(BaseBuiltOp):
    email_parts: Mailbox = Field(description="Divides an e-mail address into its name and its domain")

    def build(self, kit: Kit) -> Any:
        spec, address = self.email_parts, kit.pl.col(self.email_parts.column).str
        prefix = f"{spec.column}_" if spec.prefix is None else spec.prefix
        return kit.lf.with_columns(
            address.extract(ADDRESS, 1).alias(f"{prefix}name"),
            address.extract(ADDRESS, 2).str.to_lowercase().alias(f"{prefix}domain"),
        )
