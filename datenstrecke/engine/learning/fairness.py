"""Whether a classifier treats the groups of a column alike."""

import math
from typing import Annotated, Any

import polars as pl
from pydantic import BaseModel, Field

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.groups import groups_count, groups_name
from datenstrecke.engine.learning.numbers import rounded

FEWEST = 20
"""A smaller group says too little to be compared."""
TINY = 0.02
"""Rates that are all below this are alike. The ratio of 0% to 1% would say that they could not differ more."""


class Fairness(BaseSpec):
    """Which groups are compared, and by what."""

    columns: Annotated[list[str], Field(min_length=1, description="Such as gender. They need not be features")]
    outcome: bool | int | str | None = Field(
        default=None, description="The class that is good to get, such as a loan. Empty is the second of two classes"
    )


class Treatment(BaseModel):
    """What one group gets. A rate is missing where no row could have it."""

    value: str
    rows: int
    selected: float
    """The share of the group that gets the outcome."""
    found: float | None
    """Of those that should get it, the share that does: the true positive rate."""
    alarmed: float | None
    """Of those that should not get it, the share that does: the false positive rate."""
    right: float | None
    """Of those that get it, the share that should: the precision."""


class Comparison(BaseModel):
    """One column. Each measure is the lowest rate of a group divided by the highest, so 1 is equal treatment."""

    column: str
    outcome: str
    groups: list[Treatment]
    measures: dict[str, float]


def fairness_compare(answers: Answers, frame: pl.DataFrame, spec: Fairness) -> list[Comparison]:
    classes = answers.model.classes
    if spec.outcome is None and not answers.binary:
        raise StepError("Name the outcome of the fairness report: the model has more than two classes")
    outcome = classes[1] if spec.outcome is None else spec.outcome
    if outcome not in classes:
        raise StepError(f"The model never predicts {outcome}. Its classes: {', '.join(map(str, classes))}")
    return [column_compare(answers, frame[name], outcome) for name in spec.columns]


def column_compare(answers: Answers, column: pl.Series, outcome: Any) -> Comparison:
    named, groups = groups_name(column), []
    for value, rows in groups_count(column, named):
        part = answers.part(named == value)
        should, gets = part.truth == outcome, part.predicted == outcome
        groups.append(
            Treatment(
                value=value,
                rows=rows,
                selected=rounded(gets.mean()),
                found=rate(gets, should),
                alarmed=rate(gets, ~should),
                right=rate(should, gets),
            )
        )
    compared = [group for group in groups if group.rows >= FEWEST]
    alarmed = ratio([group.alarmed for group in compared])
    found = ratio([group.found for group in compared])
    measures = {
        "demographic_parity": ratio([group.selected for group in compared]),
        "equal_opportunity": found,
        "equalized_odds": min(found, alarmed, key=lambda value: math.inf if value is None else value),
        "predictive_parity": ratio([group.right for group in compared]),
    }
    known = {name: value for name, value in measures.items() if value is not None}
    return Comparison(column=column.name, outcome=str(outcome), groups=groups, measures=known)


def rate(hit: Any, among: Any) -> float | None:
    """The share of the rows in `among` that are a hit."""
    return rounded(hit[among].mean()) if among.any() else None


def ratio(rates: list[float | None]) -> float | None:
    known = [value for value in rates if value is not None]
    if len(known) < 2:
        return None
    return rounded(min(known) / max(known)) if max(known) >= TINY else 1.0
