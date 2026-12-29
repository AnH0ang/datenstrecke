import polars as pl
import pytest

from datenstrecke.learning.counterfactuals import Search
from datenstrecke.learning.features import matrix
from tests.learning.samples import CUSTOMERS, FEATURES, leaves


def test_a_counterfactual_changes_as_little_as_possible() -> None:
    rows = matrix(CUSTOMERS, FEATURES)
    row = {"spend": 10.0, "age": 30.0, "plan": "pro", "noise": 5.0}

    def stays(frame: pl.DataFrame) -> list[bool]:
        return [not value for value in leaves().labels(frame)]

    search = Search(row=row, sample=rows, wanted=stays)
    best = search.run(3)[0]
    assert search.changed(best) == ["spend"]
    # The nearest spend at which a customer on this plan stays.
    assert best["spend"] == pytest.approx(40, abs=1)
    assert Search(row=row, sample=rows, wanted=stays, fixed=frozenset({"spend"})).run(3) == []
