import pytest

from datenstrecke.registry.documents.plots import PLOTS, curve_draw, curves_draw, ticks


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (0, 1, [0, 0.2, 0.4, 0.6, 0.8, 1]),
        (-7.3, 12.1, [-5, 0, 5, 10]),
        (980, 1020, [980, 990, 1000, 1010, 1020]),
        (3, 3, [3]),
    ],
)
def test_ticks_are_round_numbers(low, high, expected):
    assert ticks(low, high) == expected


def test_both_axes_of_a_diagonal_are_the_same():
    drawing = curve_draw(PLOTS["actual_predicted"], [[0, 5], [10, 5]])
    assert drawing.dots == [(0, 100), (300, 100)]
    assert drawing.diagonal == (0, 200, 300, 0)


def test_bars_touch_the_axis_and_fill_the_width():
    drawing = curve_draw(PLOTS["residual_density"], [[-1, 0.25], [0, 0.5], [1, 0.25]])
    assert drawing.bars == [(0, 100, 100), (100, 0, 200), (200, 100, 100)]
    assert drawing.bar_width == 98.5


def test_what_has_no_drawing_is_left_out():
    drawings = curves_draw({"density": [[0, 1, 2], [1, 2, 3]], "roc": [[0, 0]], "gain": [[0, 0], [1, 1]]})
    assert [drawing.spec.title for drawing in drawings] == ["Cumulative gain"]
