"""The types of columns that several tables share."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import mapped_column

from datenstrecke.server.lib.crypt import cipher


class EncryptedText(TypeDecorator[str]):
    """A text that nobody can read in the database. An empty one is stored as nothing."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        return cipher().encrypt(value.encode()).decode() if value else None

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        return cipher().decrypt(value.encode()).decode() if value else value


class EncryptedJson(TypeDecorator[dict[str, Any]]):
    """JSON whose keys can be read, and whose values cannot."""

    impl = JSONB
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        return values_map(value, lambda text: cipher().encrypt(text.encode()).decode())

    def process_result_value(self, value: Any, dialect: Dialect) -> Any:
        return values_map(value, lambda text: cipher().decrypt(text.encode()).decode())


def values_map(value: Any, change: Any) -> Any:
    match value:
        case dict():
            return {key: values_map(item, change) for key, item in value.items()}
        case list():
            return [values_map(item, change) for item in value]
        case None:
            return None
        case _:
            return change(str(value))


Name = Annotated[str, mapped_column(String(64))]
Node = Annotated[str, mapped_column(String(128))]
"""A dataset, a transform or an environment."""
Fingerprint = Annotated[str, mapped_column(String(32))]
Commit = Annotated[str, mapped_column(String(40), default="")]
Label = Annotated[str, mapped_column(String(200), default="")]
Problem = Annotated[str, mapped_column(String(500), default="")]
LongText = Annotated[str, mapped_column(Text, default="")]
Big = Annotated[int, mapped_column(BigInteger)]
Moment = Annotated[datetime, mapped_column(DateTime(timezone=True))]
JsonDict = Annotated[dict[str, Any], mapped_column(JSONB, default=dict)]
JsonList = Annotated[list[Any], mapped_column(JSONB, default=list)]
Secrets = Annotated[dict[str, Any], mapped_column(EncryptedJson, default=dict)]


def owned(target: str, **options: Any) -> Any:
    """A row that goes when the row that it belongs to goes. The database sees to that."""
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), **options)


def remembered(target: str, **options: Any) -> Any:
    """Forgets a row that goes."""
    return mapped_column(ForeignKey(target, ondelete="SET NULL"), **options)


def needed(target: str, **options: Any) -> Any:
    """Keeps a row from going. Checked at the end of a transaction, so that a project can take both along."""
    return mapped_column(ForeignKey(target, deferrable=True, initially="DEFERRED"), **options)


__all__ = [
    "UUID", "Big", "Commit", "EncryptedJson", "EncryptedText", "Fingerprint", "JsonDict", "JsonList", "Label",
    "LongText", "Moment", "Name", "Node", "Problem", "Secrets", "needed", "owned", "remembered",
]  # fmt: skip
