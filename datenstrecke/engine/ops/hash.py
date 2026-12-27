from typing import Any

from pydantic import Field

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Hashing(BaseChange):
    salt: str = Field(default="", description="A text in front of every value, so that nobody can look the hash up")


class Hash(BaseColumnsOp):
    hash: Hashing = Field(description="Replaces values by their SHA-256 hash. Equal values stay equal")

    def change(self, column: Any, kit: Kit) -> Any:
        return kit.ds.hash_text(column, salt=kit.context.text(self.hash.salt))
