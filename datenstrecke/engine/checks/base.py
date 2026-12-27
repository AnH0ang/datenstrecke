import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Family


@dataclass(frozen=True)
class Subject:
    """What a check looks at: the new snapshot and, where it compares, a reference."""

    frame: pl.LazyFrame
    schema: pl.Schema
    context: Context
    metrics: dict[str, float] = field(default_factory=dict)
    current_metrics: dict[str, float] = field(default_factory=dict)
    references: dict[str, pl.LazyFrame] = field(default_factory=dict)


@dataclass(frozen=True)
class Verdict:
    passed: bool
    detail: str = ""
    value: float | None = None


class CheckResult(BaseModel):
    node: str = ""
    """The data node that was checked."""
    key: str
    index: int
    type: str
    label: str
    severity: Literal["error", "warn"]
    status: Literal["passed", "failed", "waiting"]
    detail: str = ""
    value: float | None = None


class Check(Family, ABC):
    """An assertion on a new snapshot. Its first field is its key in YAML."""

    registry: ClassVar[dict[str, type[Family]]] = {}
    severity: Literal["error", "warn"] = "error"

    @classmethod
    def tag(cls) -> str:
        name, field = next(item for item in cls.model_fields.items() if item[0] != "severity")
        return field.alias or name

    @staticmethod
    def tag_of(value: Any) -> str | None:
        if isinstance(value, dict):
            return next((key for key in value if key != "severity"), None)
        return value.tag() if isinstance(value, Check) else None

    def label(self) -> str:
        value = self.model_dump(mode="json", by_alias=True, exclude_defaults=True, exclude={"severity"}).get(self.tag())
        return f"{self.tag()}: {value if isinstance(value, str) else json.dumps(value)}"

    def key(self, context: Context, salt: str = "") -> str:
        """Identifies a result. A changed bound, variable or reference makes a new key."""
        definition = json.dumps(
            context.resolve(self.model_dump(mode="json", by_alias=True)), sort_keys=True, default=str
        )
        return hashlib.blake2b(f"{definition}|{salt}".encode(), digest_size=8).hexdigest()

    def reference(self) -> str | None:
        """What the check compares with: a data node, or `previous` for the snapshot before."""
        return None

    def computed(self, context: Context) -> str | None:
        """A boolean SQL expression per row that the aggregation needs."""
        return None

    @abstractmethod
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        """Expressions for the one aggregation that all checks of a node share."""

    @abstractmethod
    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict: ...

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame | None:
        """The rows that break the check, where single rows can."""
        return None


def counted(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"
