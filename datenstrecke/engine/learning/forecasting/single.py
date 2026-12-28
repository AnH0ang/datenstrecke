"""Ways to go on with one series from nothing but its own values. They learn anew whenever they are asked."""

import warnings
from collections.abc import Callable
from itertools import pairwise
from typing import Any

LONGEST = 1_000
"""Older steps than these say little, and cost time."""


def naive(values: Any, season: int, steps: int) -> Any:
    """The last value again and again."""
    import numpy as np

    return np.full(steps, values[-1])


def seasonal_naive(values: Any, season: int, steps: int) -> Any:
    """The last season again and again."""
    import numpy as np

    return np.resize(values[-season:], steps)


def croston(values: Any, season: int, steps: int) -> Any:
    """How much is usual when there is something, spread over how long that usually takes (Syntetos and Boylan)."""
    import numpy as np

    places = np.flatnonzero(values)
    if not len(places):
        return np.zeros(steps)
    pace = 0.1
    size, wait = values[places[0]], places[0] + 1.0
    for before, place in pairwise(places):
        size += pace * (values[place] - size)
        wait += pace * (place - before - wait)
    return np.full(steps, (1 - pace / 2) * size / wait)


def ets(values: Any, season: int, steps: int) -> Any:
    """Exponential smoothing: without a trend, with one, or with one that fades. The best of them by AICc."""
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel

    def shaped(rest: Any) -> Any:
        ways: list[dict[str, Any]] = [{}, {"trend": "add"}, {"trend": "add", "damped_trend": True}]
        fits: list[Any] = [ETSModel(rest, **way).fit(disp=False) for way in ways]
        return min(fits, key=lambda fit: fit.aicc).forecast(steps)

    return seasoned(values, season, steps, shaped)


def arima(values: Any, season: int, steps: int) -> Any:
    """ARIMA on what the season leaves. A test says whether to look at the changes, and AICc how far to look back."""
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.stattools import adfuller

    def shaped(rest: Any) -> Any:
        steady = adfuller(rest)[1] < 0.05
        fits = [
            ARIMA(rest, order=(back, int(not steady), shocks)).fit()
            for back, shocks in [(1, 0), (0, 1), (1, 1), (2, 2)]
        ]
        return min(fits, key=lambda fit: fit.aicc).forecast(steps)

    return seasoned(values, season, steps, shaped)


def theta(values: Any, season: int, steps: int) -> Any:
    """Halfway between the straight trend and exponential smoothing."""
    from statsmodels.tsa.forecasting.theta import ThetaModel

    return seasoned(
        values, season, steps, lambda rest: ThetaModel(rest, deseasonalize=False).fit().forecast(steps).to_numpy()
    )


def seasoned(values: Any, season: int, steps: int, shaped: Callable[[Any], Any]) -> Any:
    """Take the season away (STL), go on with the rest, and put the last season back."""
    import numpy as np
    from statsmodels.tsa.seasonal import STL

    if season == 1 or len(values) < 2 * season + 1:
        return shaped(values)
    found = STL(values, period=season, robust=True).fit().seasonal
    return shaped(values - found) + np.resize(found[-season:], steps)


SINGLE: dict[str, Callable[[Any, int, int], Any]] = {
    "naive": naive, "seasonal_naive": seasonal_naive, "croston": croston, "ets": ets, "arima": arima, "theta": theta,
}  # fmt: skip


def series_continue(name: str, values: Any, season: int, steps: int) -> Any:
    """The next steps of one series. Where a method fails, the last season goes on."""
    import numpy as np

    values = values[~np.isnan(values)][-LONGEST:]
    if np.ptp(values) == 0 or len(values) < 2:
        return naive(values, season, steps)
    with warnings.catch_warnings():
        # That a search did not end is no news to anybody who can choose another method.
        warnings.simplefilter("ignore")
        try:
            found = SINGLE[name](values, season, steps)
        except (ValueError, IndexError, ZeroDivisionError):
            found = np.array([np.nan])
    return found if np.isfinite(found).all() else seasonal_naive(values, min(season, len(values)), steps)
