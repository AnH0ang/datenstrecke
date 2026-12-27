import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseKeyed
from datenstrecke.engine.hashing import digest

type Status = Literal["passed", "failed", "waiting"]


@dataclass(frozen=True)
class Subject:
    """What a check looks at: the new snapshot and, where it compares, a reference."""

    frame: pl.LazyFrame
    context: Context
    metrics: dict[str, float] = field(default_factory=dict)
    current_metrics: dict[str, float] = field(default_factory=dict)
    references: dict[str, pl.LazyFrame] = field(default_factory=dict)
    approved: bool = False


@dataclass(frozen=True)
class Verdict:
    status: Status
    detail: str = ""
    value: float | None = None

    @classmethod
    def of(cls, passed: bool, detail: str = "", value: float | None = None) -> "Verdict":
        return cls("passed" if passed else "failed", detail, value)


class CheckResult(BaseModel):
    node: str = ""
    """The dataset that was checked."""
    key: str
    index: int
    type: str
    label: str
    severity: Literal["error", "warn"]
    status: Status
    detail: str = ""
    value: float | None = None

    @property
    def blocks(self) -> bool:
        return self.status == "failed" and self.severity == "error"


class BaseCheck(BaseKeyed, ABC):
    """An assertion on a new snapshot."""

    registry: ClassVar[dict[str, Any]] = {}
    shared: ClassVar[set[str]] = {"severity"}
    severity: Literal["error", "warn"] = "error"

    def label(self) -> str:
        value = self.model_dump(mode="json", by_alias=True, exclude_defaults=True, exclude={"severity"}).get(self.tag())
        return f"{self.tag()}: {value if isinstance(value, str) else json.dumps(value)}"

    def key(self, context: Context, salt: str = "") -> str:
        """Identifies a result. A changed bound, variable or reference makes a new key."""
        definition = context.resolve(self.model_dump(mode="json", by_alias=True))
        return digest(f"{json.dumps(definition, sort_keys=True, default=str)}|{salt}")

    def reference(self) -> str | None:
        """What the check compares with: a dataset, or `previous` for the snapshot before."""
        return None

    def rule(self, context: Context) -> str:
        """A boolean SQL expression per row. The aggregation finds it as the column `computed`."""
        return ""

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        """Expressions for the one aggregation that all checks of a dataset share."""
        return {}

    @abstractmethod
    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict: ...

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame | None:
        """The rows that break the check, where single rows can."""
        return None


def counted(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"
