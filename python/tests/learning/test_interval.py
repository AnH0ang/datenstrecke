import numpy as np
import pytest

from datenstrecke.learning.interval import Interval


def test_an_interval_holds_the_share_it_promises() -> None:
    random = np.random.default_rng(0)

    def draw(count: int) -> tuple[np.ndarray, np.ndarray]:
        predicted = random.uniform(0, 100, count)
        return predicted + random.normal(size=count) * (1 + predicted / 10), predicted

    interval = Interval.learn(0.9, *draw(4000))
    truth, predicted = draw(20_000)
    low, high = interval.around(predicted)
    assert ((low <= truth) & (truth <= high)).mean() == pytest.approx(0.9, abs=0.02)
    # The errors grow with the prediction, and the interval with them.
    assert (high - low)[predicted > 90].mean() > 3 * (high - low)[predicted < 10].mean()


def test_an_interval_of_the_same_prediction_for_every_row() -> None:
    interval = Interval.learn(0.8, np.arange(300.0), np.full(300, 150.0))
    low, high = interval.around(np.array([150.0]))
    assert (low[0], high[0]) == (pytest.approx(29, abs=1.5), pytest.approx(270, abs=1.5))
