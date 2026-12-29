from typing import Any, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.checks.base import BaseCheck, Subject
from datenstrecke.checks.bounds import Bounds, Verdict, figure
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec, unset
from datenstrecke.core.messages import column_missing
from datenstrecke.drift import DISTANCE, PSI, ColumnDrift, Measure, column_compare
from datenstrecke.drift.measures import NAMES
from datenstrecke.drift.values import columns_shared


class ColumnLimit(BaseSpec):
    """What counts for one column. It takes what it leaves out from the check, as long as both measure the same."""

    measure: Measure | None = None
    max: float | None = Field(default=None, gt=0)
    warn: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def nested(self) -> Self:
        if self.max is not None and self.warn is not None and self.warn > self.max:
            raise ValueError("`warn` has to be smaller than `max`, or it never warns")
        return self


class DriftBound(BaseSpec):
    against: str = Field(description="A model, for its training data, a dataset, or `previous`")
    max_psi: float = Field(default=PSI, gt=0, description="The same as `max`, for the measure psi")
    columns: list[str] = Field(
        default=[], description="Empty means every column both sides have, without times and free text"
    )
    warn: float | None = Field(
        default=None, exclude_if=unset, gt=0, description="A smaller value, from which it only warns"
    )
    measure: Measure = Field(
        default="psi",
        exclude_if=lambda name: name == "psi",
        description="How the distance is measured. kolmogorov_smirnov is for numbers, and texts get total_variation",
    )
    max: float | None = Field(
        default=None,
        exclude_if=unset,
        gt=0,
        description="The largest value. Empty is 0.2 for psi and 0.1 for the others",
    )
    bounds: dict[str, ColumnLimit] = Field(
        default={}, exclude_if=unset, description="Columns with a measure or with bounds of their own"
    )

    @model_validator(mode="after")
    def one_limit(self) -> Self:
        if self.max_psi != PSI and (self.max is not None or self.measure != "psi"):
            raise ValueError("`max_psi` belongs to the measure psi. Give `max` alone")
        left = [name for name in self.bounds if self.columns and name not in self.columns]
        if left:
            raise ValueError(f"`bounds` names {', '.join(left)}, which `columns` leaves out")
        return self

    @property
    def limit(self) -> float:
        return self.max or (self.max_psi if self.measure == "psi" else DISTANCE)

    def compare(self, reference: pl.LazyFrame, frame: pl.LazyFrame, column: str) -> ColumnDrift:
        """The drift of a column with the bounds that count for it."""
        own = self.bounds.get(column, ColumnLimit())
        same = own.measure in (None, self.measure)
        most = own.max or (self.limit if same else PSI if own.measure == "psi" else DISTANCE)
        # A warning of the check would never come where the column fails earlier.
        warn = own.warn or (self.warn if same and self.warn is not None and self.warn <= most else None)
        measure, value = column_compare(reference, frame, column, own.measure or self.measure)
        return ColumnDrift(name=column, measure=measure, value=value, max=most, warn=warn)


class Drift(BaseCheck):
    drift: DriftBound = Field(description="A distribution stays close to a reference")

    def reference(self) -> str:
        return self.drift.against

    def bounds(self) -> Bounds:
        return Bounds(max=self.drift.limit, warn_max=self.drift.warn)

    def named(self) -> list[str]:
        return list(dict.fromkeys([*self.drift.columns, *self.drift.bounds]))

    def trial(self, subject: Subject) -> None:
        reference = subject.references.get(self.drift.against)
        for frame in [subject.frame, *([] if reference is None else [reference])]:
            known = frame.collect_schema().names()
            for name in self.named():
                if name not in known:
                    raise DefinitionError(column_missing(name, known))

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        reference = subject.references.get(self.drift.against)
        if reference is None:
            absent = subject.absent.get(self.drift.against)
            # A build that went through until now does not stop because of it, but it is no pass either.
            return (
                Verdict("failed", absent, severity="warn")
                if absent
                else Verdict("passed", "nothing to compare with yet")
            )
        known = reference.collect_schema().names()
        missing = [name for name in self.named() if name not in known]
        if missing:
            return Verdict("failed", f"{self.drift.against} has no column {', '.join(missing)} to compare with")
        # A column with a bound of its own is compared as well, also when nobody else would.
        chosen = self.drift.columns or [*columns_shared(reference, subject.frame), *self.drift.bounds]
        columns = list(dict.fromkeys(chosen))
        if not columns:
            return Verdict("passed", "no shared column to compare")
        found = [self.drift.compare(reference, subject.frame, column) for column in columns]
        return self.judge(found)

    def judge(self, found: list[ColumnDrift]) -> Verdict:
        """The verdict about the worst column, which carries the results of all."""
        rank = {"passed": 0, "warned": 1, "failed": 2}
        ordered = sorted(found, key=lambda column: (rank[column.status], column.reach, column.name), reverse=True)
        worst, others = ordered[0], [column.name for column in ordered[1:] if column.status != "passed"]
        bounds = Bounds(max=worst.max, warn_max=worst.warn)
        verdict = bounds.judge(worst.value, lambda text: f"{worst.name} has {NAMES[worst.measure]} {text}", figure)
        more = f" and {len(others) - 3} more" if len(others) > 3 else ""
        detail = f"{verdict.detail}. Also {', '.join(others[:3])}{more}" if others else verdict.detail
        return Verdict(verdict.status, detail, verdict.value, bounds, verdict.severity, found)
