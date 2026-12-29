"""How rows are divided into those to learn from and those to measure on."""

import polars as pl

from datenstrecke.learning.validation import Validation


def test_time_is_never_turned_around() -> None:
    rows = pl.DataFrame({"day": [day // 3 for day in range(90)], "y": [0, 1] * 45})
    days = rows.sample(fraction=1, shuffle=True, seed=1)
    for rule, count in ((Validation(folds=4, order="day"), 4), (Validation(holdout=0.2, order="day"), 1)):
        parts = rule.divide(days, "y", "classification", 0)
        assert len(parts) == count
        assert all(rest["day"].max() < held["day"].min() for rest, held in parts)  # type: ignore[operator]
    assert parts[0][1].height == 18


def test_a_group_is_never_on_both_sides() -> None:
    rows = pl.DataFrame(
        {"who": [i % 30 for i in range(300)], "where": ["a", "b"] * 150, "y": [i % 2 for i in range(300)]}
    )
    for rule in (Validation(folds=5, by=["who"]), Validation(holdout=0.2, by=["who", "where"])):
        for task in ("classification", "regression"):
            for rest, held in rule.divide(rows, "y", task, 0):  # type: ignore[arg-type]
                assert rest.join(held, on=rule.by, how="semi").is_empty()
                assert held.height
