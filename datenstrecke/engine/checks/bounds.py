"""What the number behind a check is compared with, and what comes of it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Context, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from datenstrecke.engine.drift import ColumnDrift
from datenstrecke.engine.family import BaseSpec

type Status = Literal["passed", "failed", "waiting"]
type Severity = Literal["error", "warn"]
type Writer = Callable[[float, int], str]
"""Writes a number with its usual digits and so many more."""


class Range(BaseSpec):
    """The bounds from which a check warns. They lie inside of the ones from which it fails."""

    min: float | None = None
    max: float | None = None


class Bounds(BaseModel):
    """The bounds that counted for a result. Outside of them a check fails, or warns outside of the inner ones."""

    model_config = ConfigDict(frozen=True)

    min: float | None = None
    max: float | None = None
    warn_min: float | None = None
    warn_max: float | None = None

    @property
    def nested(self) -> bool:
        """Whether the bounds that warn lie inside of the ones that fail."""
        low = self.min is None or self.warn_min is None or self.min <= self.warn_min
        return low and (self.max is None or self.warn_max is None or self.warn_max <= self.max)

    @property
    def expected(self) -> tuple[float | None, float | None]:
        """The range without a warning. The charts of the Studio call the same one expected."""
        least = max((low for low in (self.min, self.warn_min) if low is not None), default=None)
        return least, min((high for high in (self.max, self.warn_max) if high is not None), default=None)

    def judge(self, value: float, found: Callable[[str], str], write: Writer) -> "Verdict":
        """`found` says what the value is, given its text."""
        least, most = self.expected
        if least is not None and value < least:
            near, far, words = least, self.min, ("at least", "below")
            fails = far is not None and value < far
        elif most is not None and value > most:
            near, far, words = most, self.max, ("at most", "above")
            fails = far is not None and value > far
        else:
            return Verdict("passed", found(write(value, 0)), value, self)
        named = [near, far] if fails and far is not None and far != near else [near]
        # With the usual digits, 94.98% can read as 95%, and the failure as a pass.
        more = next(
            (more for more in range(15) if write(value, more) not in [write(bound, more) for bound in named]), 0
        )
        detail = f"{found(write(value, more))}, expected {words[0]} {write(near, more)}"
        detail += f", fails {words[1]} {write(named[1], more)}" if named[1:] else ""
        return Verdict("failed", detail, value, self, "error" if fails else "warn")


@dataclass(frozen=True)
class Verdict:
    status: Status
    detail: str = ""
    value: float | None = None
    bounds: Bounds = field(default_factory=Bounds)
    severity: Severity = "error"
    """`warn` where only a bound for a warning is broken. A check that only warns turns an error into a warning too."""
    columns: list[ColumnDrift] = field(default_factory=list)
    """The single results behind the value, where a check judges several columns."""

    @classmethod
    def of(cls, passed: bool, detail: str = "", value: float | None = None) -> "Verdict":
        return cls("passed" if passed else "failed", detail, value)


def counted(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def figure(value: float, more: int = 0) -> str:
    """A number that can have any size, such as 1,234,568 or 0.01235."""
    return written(value, 4, more)


def percent(share: float, more: int = 0) -> str:
    return f"{written(100 * share, 3, more)}%"


def written(value: float, digits: int, more: int) -> str:
    """At least so many digits, and never less than the whole number. It rounds as the Studio does, half up."""
    exact = Decimal(value)
    context = Context(prec=max(digits, exact.adjusted() + 1) + more, rounding=ROUND_HALF_UP)
    return f"{context.create_decimal(exact).normalize():,f}"
