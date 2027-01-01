"""Each suggestion is a step that works and that fits what the column holds."""

from datetime import date, datetime

import polars as pl
import pytest

from datenstrecke.core.expressions import Context
from datenstrecke.flows.suggestions import MOST, Suggestion, identifier, suggestions
from datenstrecke.ops import BaseOp
from datenstrecke.snapshots.statistics import statistics

CONTEXT = Context(run_date=date(2026, 12, 26))
ROWS = 40

CASES = {
    "Change to a number": ([str(index) for index in range(ROWS)], pl.Int64),
    "Change to a date": (["2026-01-31", "2026-02-01"] * 20, pl.Date),
    "Change to a time": (["2026-01-31 10:00", "2026-02-01T10:00:01"] * 20, pl.Datetime),
    "Remove outer spaces": ([" a", "b"] * 20, pl.String),
    "Turn empty texts into null": (["", "b"] * 20, pl.String),
    "Write in lower case": (["A", "a"] * 20, pl.String),
    "Turn into true and false": (["Yes", "no"] * 20, pl.Boolean),
    "Split at ; into a list": (["a;b", "c"] * 20, pl.List(pl.String)),
    "Change to whole numbers": ([1.0, 2.0] * 20, pl.Int64),
}


def found(values: list, name: str = "x") -> list[Suggestion]:
    series = pl.Series(name, values)
    return suggestions(series, statistics(series.to_frame().lazy(), len(series))[0])


def applied(suggestion: Suggestion, values: list, name: str = "x") -> pl.DataFrame:
    return BaseOp.parse(suggestion.op).apply(pl.LazyFrame({name: values}), {}, CONTEXT).collect()


@pytest.mark.parametrize("title", CASES)
def test_the_first_suggestion_fits_the_content(title: str) -> None:
    values, dtype = CASES[title]
    first = found(values)[0]
    assert first.title == title
    assert applied(first, values)["x"].dtype == dtype


def test_values_that_do_not_fit_are_counted() -> None:
    values = [*map(str, range(38)), "n/a", "?"]
    first = found(values)[0]
    assert first.reason == "No number in 2 of 40 values, which become null"
    assert applied(first, values)["x"].null_count() == 2


def test_a_code_with_leading_zeros_is_no_number() -> None:
    assert "Change to a number" not in [item.title for item in found([f"0{index}" for index in range(ROWS)])]


def test_a_german_date() -> None:
    values = ["1.2.2026", "31.12.2026"] * 20
    assert applied(found(values)[0], values)["x"].max() == date(2026, 12, 31)


def test_a_german_number() -> None:
    values = ["1.234,50", "-89,90", "12"] * 10
    first = found(values)[0]
    assert (first.title, first.reason) == ("Change to a number", "Every value is a number such as 1.234,56")
    assert applied(first, values)["x"].to_list()[:3] == [1234.5, -89.9, 12.0]
    # Without a comma, nobody knows whether 1.234 is a thousand.
    assert found(["1.234", "2.500"] * 10)[0].op == {"cast": {"x": "Float64"}}


def test_extreme_values_go_and_nulls_stay() -> None:
    values = [*range(38), 10**6, None]
    first = found(values)[0]
    assert first.title == "Leave out extreme values"
    kept = applied(first, values)["x"]
    assert (len(kept), kept.max(), kept.null_count()) == (39, 37, 1)


@pytest.mark.parametrize(
    ("values", "titles"),
    [
        ([None] * 5, ["Drop the column"]),
        ([7] * 5, ["Drop the column"]),
        (
            [None, 1.5, 2.5],
            ["Drop the rows with nulls", "Fill the nulls with 0", "Fill the nulls with the median"],
        ),
        ([*range(39), 0], ["Keep one row per value"]),
        ([date(2026, 1, 5), date(2026, 2, 5)], ["Take the month"]),
        ([datetime(2026, 1, 5), datetime(2026, 1, 6)], ["Change to a date"]),
        ([[1, 2], [3]], ["One row per item", "Count the items"]),
        (["a@b.de", "c@d.de"], ["Split into name and domain"]),
        (["https://a.de/x", "https://b.de"], ["Take the host and the path"]),
        ([1.5, 2.5, 3.5], []),
        ([], []),
    ],
)
def test_what_fits_other_columns(values: list, titles: list[str]) -> None:
    offered = found(values)
    assert [item.title for item in offered] == titles
    for item in offered:
        applied(item, values)


def test_only_the_best_ones_are_offered() -> None:
    assert len(found([" a", "A", "", None, "a"] * 20)) == MOST


@pytest.mark.parametrize(
    ("name", "written"),
    [("amount", "amount"), ("order", '"order"'), ("Tariff", "Tariff"), ("a b", '"a b"'), ('5"', '"5"""')],
)
def test_a_name_has_quotes_only_where_sql_needs_them(name: str, written: str) -> None:
    assert identifier(name) == written
    values = [" a", "b"]
    assert applied(found(values, name)[0], values, name)[name].to_list() == ["a", "b"]
