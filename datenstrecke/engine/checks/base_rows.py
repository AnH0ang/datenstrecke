from abc import ABC
from typing import Self

from pydantic import Field, NonNegativeInt, model_validator

from datenstrecke.engine.checks.base import BaseCheck
from datenstrecke.engine.checks.bounds import Bounds, Verdict, counted, figure, percent
from datenstrecke.engine.family import BaseSpec, unset


class Tolerance(BaseSpec):
    """How many rows may break a rule: a number of them, or a share."""

    rows: NonNegativeInt | None = None
    share: float | None = Field(default=None, ge=0, le=1, description="Of all rows, such as 0.01 for 1%")
    warn: float | None = Field(default=None, ge=0, description="More than this many, or than this share, only warns")

    @model_validator(mode="after")
    def one_measure(self) -> Self:
        if (self.rows is None) == (self.share is None):
            raise ValueError("Give either rows or share")
        return self


class BaseRowCheck(BaseCheck, ABC):
    """A rule for every row, which some of them may break if there is a tolerance."""

    tolerance: Tolerance | None = Field(default=None, exclude_if=unset, description="How many rows may break the rule")

    def bounds(self) -> Bounds:
        if self.tolerance is None:
            return Bounds()
        most = self.tolerance.rows if self.tolerance.share is None else self.tolerance.share
        return Bounds(max=most, warn_max=self.tolerance.warn)

    def judged(self, detail: str, broken: int, rows: int, value: float | None = None) -> Verdict:
        """`detail` says what was found. Without a tolerance, `value` can count something else than rows."""
        if self.tolerance is None:
            return Verdict.of(not broken, detail, broken if value is None else value)
        everything = counted(rows, "row", "rows")
        value, write = (broken, figure) if self.tolerance.share is None else (broken / rows if rows else 0, percent)
        return self.bounds().judge(value, lambda text: f"{detail}, in {text} of {everything}" if broken else "", write)
