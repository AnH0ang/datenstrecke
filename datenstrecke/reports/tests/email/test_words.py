"""Numbers in an email read as they do in the Studio."""

from datetime import datetime

import pytest

from datenstrecke.explorations.types.listing import TotalAnswer
from datenstrecke.reports.email.words import cell_text, figure, percent, place_label, time_label, total_text
from datenstrecke.reports.reading import Column


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0, "0"),
        (1200, "1,200"),
        (28514.0, "28,514"),
        (4.945833, "4.946"),
        (1234.5, "1,235"),
        (12345.6, "12,346"),
        (0.00012345, "0.0001235"),
        (-2.5, "-2.5"),
        (float("inf"), "–"),
    ],
)
def test_a_number_has_the_digits_that_help(value, text):
    assert figure(value) == text


def test_a_share_that_is_there_never_shows_as_nothing():
    assert [percent(part) for part in (0.25, 0, 0.0001, -0.0001, 1.5)] == [
        "25.0%",
        "0.0%",
        "< 0.1%",
        "> -0.1%",
        "150.0%",
    ]


def test_a_cell_shows_any_value():
    plain, part = Column(name="a", type="Int64"), Column(name="a", type="Decimal(10, 2)", whole=50)
    values = [None, 3, True, "x", "2026-01-05T08:00:00", [1, None], {"a": 1.5}]
    assert [cell_text(value, plain) for value in values] == [
        "–", "3", "true", "x", "2026-01-05 08:00:00", "1, null", "1.5",
    ]  # fmt: skip
    assert [cell_text("12.50", part), cell_text(None, part)] == ["25.0%", "–"]
    assert cell_text(3, Column(name="a", type="Int64", whole=0)) == "–"


def test_a_total_that_is_no_sum_says_so():
    column = Column(name="a", type="Int64", whole=200)

    def text(measure, value):
        return total_text(TotalAnswer(column="a", measure=measure, value=value), column)

    assert [text("sum", 200), text("mean", 50), text("count", 7), text("distinct", 3), text("sum", None)] == [
        "100.0%", "mean 25.0%", "7 rows", "3 different", "–",
    ]  # fmt: skip


def test_a_place_on_an_axis_has_a_name():
    at = datetime(2026, 2, 5, 8, 30)
    assert [time_label(at, every) for every in ("year", "quarter", "month", "week", "hour", "")] == [
        "2026", "Q1 2026", "Feb 2026", "5 Feb 2026", "5 Feb, 08:30", "5 Feb 2026, 08:30",
    ]  # fmt: skip
    assert place_label("2026-02-05", "time", None, "day") == "5 Feb 2026"
    assert place_label(10.0, "number", 2.5, "") == "10 to 12.5"
    assert place_label("north", "category", None, "") == "north"
