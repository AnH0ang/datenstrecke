"""The checks of a dataset. A check is one class, and the field that only it has is its key in YAML."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Annotated, Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel, Field, NonNegativeInt, model_validator

from datenstrecke.engine.dtypes import TypeName, type_parse
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Keyed, Strict
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.ops import Columns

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


class Check(Keyed, ABC):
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


# ------------------------------------------------------------------ rows


class UniqueKey(Check):
    unique: Columns = Field(description="The listed columns identify each row")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"repeated": pl.len() - pl.struct(self.unique).n_unique()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        repeated = values["repeated"]
        detail = f"{counted(repeated, 'row repeats', 'rows repeat')} an earlier key" if repeated else ""
        return Verdict.of(not repeated, detail, repeated)

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.struct(self.unique).is_duplicated()).sort(self.unique)


class NotNull(Check):
    not_null: Columns = Field(description="No listed column contains a null")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {column: pl.col(column).null_count() for column in self.not_null}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        found = [f"{column} has {counted(count, 'null', 'nulls')}" for column, count in values.items() if count]
        return Verdict.of(not found, ", ".join(found), sum(values.values()))

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.any_horizontal(pl.col(self.not_null).is_null()))


class AcceptedValues(Check):
    accepted_values: Annotated[
        dict[str, list[str | int | float | bool]],
        Field(min_length=1, description="A column holds only listed values"),
    ]

    def outside(self) -> dict[str, pl.Expr]:
        return {
            column: pl.col(column).is_not_null() & ~pl.col(column).is_in(values)
            for column, values in self.accepted_values.items()
        }

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {column: outside.sum() for column, outside in self.outside().items()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        found = [
            f"{name} has {counted(count, 'other value', 'other values')}" for name, count in values.items() if count
        ]
        return Verdict.of(not found, ", ".join(found), sum(values.values()))

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.any_horizontal(self.outside().values()))


class Expression(Check):
    expr: str = Field(description="The expression is true for every row")

    def rule(self, context: Context) -> str:
        return context.render(self.expr)

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"broken": (~pl.col(computed).fill_null(False)).sum()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        broken = values["broken"]
        detail = f"{counted(broken, 'row breaks', 'rows break')} the rule" if broken else ""
        return Verdict.of(not broken, detail, broken)

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.sql(f"SELECT * FROM self WHERE NOT COALESCE(({self.rule(context)}), FALSE)")


# ------------------------------------------------------------------ the whole snapshot


class Bounds(Strict):
    min: NonNegativeInt | None = None
    max: NonNegativeInt | None = None

    @model_validator(mode="after")
    def one_bound(self) -> "Bounds":
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class RowCount(Check):
    row_count: Bounds = Field(description="The row count is within bounds")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        rows, bounds = values["rows"], self.row_count
        if bounds.min is not None and rows < bounds.min:
            return Verdict("failed", f"{rows:,} rows, expected at least {bounds.min:,}", rows)
        if bounds.max is not None and rows > bounds.max:
            return Verdict("failed", f"{rows:,} rows, expected at most {bounds.max:,}", rows)
        return Verdict("passed", f"{rows:,} rows", rows)


class SchemaContract(Check):
    contract: Annotated[
        dict[str, TypeName],
        Field(alias="schema", min_length=1, description="Columns and types match a pinned contract"),
    ]

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        schema, found = subject.frame.collect_schema(), []
        for column, name in self.contract.items():
            if column not in schema:
                found.append(f"{column} is missing")
            elif schema[column] != type_parse(name):
                found.append(f"{column} is {schema[column]}, expected {name}")
        return Verdict.of(not found, ", ".join(found), len(found))


class Age(Strict):
    column: str
    max_age: Duration = Field(description="Such as 2d, counted back from the end of the run date")


class Freshness(Check):
    freshness: Age = Field(description="The newest value of a time column is recent enough")

    def key(self, context: Context, salt: str = "") -> str:
        return super().key(context, f"{salt}|{context.run_date}")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"newest": pl.col(self.freshness.column).cast(pl.Datetime("us")).max()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        newest = values["newest"]
        if newest is None:
            return Verdict("failed", f"{self.freshness.column} has no value")
        age = max(datetime.combine(subject.context.run_date, time.max) - newest, timedelta())
        passed = age <= duration_parse(self.freshness.max_age) + timedelta(days=1)
        return Verdict.of(passed, f"newest value is {newest:%Y-%m-%d %H:%M}", age / timedelta(days=1))


class DriftBound(Strict):
    against: str = Field(description="A model, for its training data, a dataset, or `previous`")
    max_psi: float = Field(default=0.2, gt=0)
    columns: list[str] = Field(default=[], description="Empty means every column both sides have")


class Drift(Check):
    drift: DriftBound = Field(description="A distribution stays close to a reference")

    def reference(self) -> str:
        return self.drift.against

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        reference = subject.references.get(self.drift.against)
        if reference is None:
            return Verdict("passed", "nothing to compare with yet")
        before, after = reference.collect_schema(), subject.frame.collect_schema()
        columns = self.drift.columns or [
            name
            for name, dtype in after.items()
            if name in before and (dtype.is_numeric() or dtype in (pl.String, pl.Boolean, pl.Categorical, pl.Enum))
        ]
        if not columns:
            return Verdict("passed", "no shared column to compare")
        score, worst = max((psi(reference, subject.frame, column), column) for column in columns)
        return Verdict.of(score <= self.drift.max_psi, f"{worst} has PSI {score:.3f}", score)


def psi(reference: pl.LazyFrame, frame: pl.LazyFrame, column: str) -> float:
    """Population stability index. Nulls are a bucket of their own, and so is every new category."""
    bucket = pl.col(column).cast(pl.String)
    if reference.collect_schema()[column].is_numeric():
        deciles = reference.select(pl.col(column).quantile(tenth / 10).alias(str(tenth)) for tenth in range(1, 10))
        breaks = sorted({value for value in deciles.collect().row(0) if value is not None})
        bucket = pl.col(column).cast(pl.Float64).cut(breaks).cast(pl.String)
    before, after = (
        side.group_by(bucket.alias("bucket")).agg((pl.len() / side.select(pl.len()).collect().item()).alias(name))
        for side, name in ((reference, "before"), (frame, "after"))
    )
    shares = before.join(after, on="bucket", how="full", nulls_equal=True).select(
        pl.col("before", "after").fill_null(0).clip(lower_bound=1e-4)
    )
    return (
        shares.select(((pl.col("after") - pl.col("before")) * (pl.col("after") / pl.col("before")).log()).sum())
        .collect()
        .item()
    )


class MetricBound(Strict):
    name: str = Field(description="Such as roc_auc")
    min: float | None = None
    max: float | None = None
    min_delta: float | None = Field(default=None, description="Smallest change against the current version")

    @model_validator(mode="after")
    def one_bound(self) -> "MetricBound":
        if self.min is None and self.max is None and self.min_delta is None:
            raise ValueError("Give min, max or min_delta")
        return self


class Metric(Check):
    metric: MetricBound = Field(description="A model metric meets a bound")

    def reference(self) -> str | None:
        return "previous" if self.metric.min_delta is not None else None

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        bound = self.metric
        if bound.name not in subject.metrics:
            return Verdict("failed", f"No metric {bound.name}. Available: {', '.join(subject.metrics) or 'none'}")
        value, current = subject.metrics[bound.name], subject.current_metrics.get(bound.name)
        shown = f"{bound.name} is {value:.4g}"
        if bound.min is not None and value < bound.min:
            return Verdict("failed", f"{shown}, expected at least {bound.min:g}", value)
        if bound.max is not None and value > bound.max:
            return Verdict("failed", f"{shown}, expected at most {bound.max:g}", value)
        if bound.min_delta is not None and current is not None and value - current < bound.min_delta:
            return Verdict("failed", f"{shown}, the current version has {current:.4g}", value)
        return Verdict("passed", shown, value)


class Approval(Check):
    approval: str = Field(description="The environment in which a person approves the new snapshot")

    def key(self, context: Context, salt: str = "") -> str:
        # A snapshot that needed no approval on a branch still needs one where it is asked for.
        return super().key(context, salt if context.environment == self.approval else context.environment)

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        if subject.context.environment != self.approval:
            return Verdict("passed", f"asked only in {self.approval}")
        return Verdict("passed", "approved") if subject.approved else Verdict("waiting", "waits for a person")
