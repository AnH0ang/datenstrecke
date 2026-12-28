import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal, Self

import polars as pl
from pydantic import BaseModel, model_validator

from datenstrecke.engine.checks.bounds import Bounds, Severity, Status, Verdict
from datenstrecke.engine.drift import ColumnDrift
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseKeyed
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.history import Build


@dataclass(frozen=True)
class Subject:
    """What a check looks at: the new snapshot and, where it compares, a reference."""

    frame: pl.LazyFrame
    context: Context
    metrics: dict[str, float] = field(default_factory=dict)
    current_metrics: dict[str, float] = field(default_factory=dict)
    references: dict[str, pl.LazyFrame] = field(default_factory=dict)
    absent: dict[str, str] = field(default_factory=dict)
    """Why a reference has no rows, where waiting for the next build does not help."""
    history: list[Build] = field(default_factory=list)
    """The builds before this one, the newest last."""
    approved: bool = False


class CheckResult(BaseModel):
    node: str = ""
    """The dataset that was checked."""
    key: str
    index: int
    type: str
    label: str
    severity: Severity
    """The one of the check, or `warn` where only a bound for a warning is broken."""
    status: Status
    detail: str = ""
    value: float | None = None
    bounds: Bounds = Bounds()
    about: str = ""
    """Which metric was judged, or what the snapshot was compared with."""
    columns: list[ColumnDrift] = []
    """The drift of every column that was compared, not only of the worst one."""

    @property
    def blocks(self) -> bool:
        return self.status == "failed" and self.severity == "error"


class BaseCheck(BaseKeyed, ABC):
    """An assertion on a new snapshot."""

    registry: ClassVar[dict[str, Any]] = {}
    shared: ClassVar[set[str]] = {"severity", "tolerance"}
    waits: ClassVar[bool] = False
    """Whether a build brings the reference up to date before this check runs."""
    severity: Literal["error", "warn"] = "error"

    @model_validator(mode="after")
    def bounds_nested(self) -> Self:
        if not self.bounds().nested:
            raise ValueError("`warn` has to lie inside of the bounds that fail, or it never warns")
        return self

    def label(self) -> str:
        value = self.model_dump(mode="json", by_alias=True, exclude_defaults=True, exclude={"severity"}).get(self.tag())
        return f"{self.tag()}: {value if isinstance(value, str) else json.dumps(value)}"

    def key(self, context: Context, salt: str = "") -> str:
        """Identifies a result. A changed bound, variable or reference makes a new key."""
        definition = context.resolve(self.model_dump(mode="json", by_alias=True))
        return digest(f"{json.dumps(definition, sort_keys=True, default=str)}|{salt}")

    def bounds(self) -> Bounds:
        """What the definition says about the value of this check. Some know more once they see the snapshot."""
        return Bounds()

    def reference(self) -> str | None:
        """What the check compares with: a dataset, or `previous` for the snapshot before."""
        return None

    def about(self) -> str:
        """What a list of results needs to know to find the ones that belong together."""
        return self.reference() or ""

    def asks(self, context: Context) -> bool:
        """Whether a person decides, and not the data."""
        return False

    def learns(self) -> int:
        """How many of the builds before this one the check looks at."""
        return 0

    def rule(self, context: Context) -> str:
        """A boolean SQL expression per row. The aggregation finds it as the column `computed`."""
        return ""

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        """Expressions for the one aggregation that all checks of a dataset share."""
        return {}

    def trial(self, subject: Subject) -> None:
        """Raise what empty tables already tell and the aggregation doesn't, such as a column of the wrong type."""
        return

    @abstractmethod
    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict: ...

    def violations(self, subject: Subject) -> pl.LazyFrame | None:
        """The rows that break the check, where single rows can."""
        return None
