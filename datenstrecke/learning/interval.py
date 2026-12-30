from typing import Any

from pydantic import BaseModel

ENDS = ("prediction_low", "prediction_high")
"""The columns that a prediction adds for its range."""


class Interval(BaseModel):
    """The range around a prediction that holds the truth in a share of the cases.

    It comes from the errors on rows that the model did not learn from (conformal prediction). Predictions of a similar
    size share their errors, so the range is wider where the model is less certain.
    """

    level: float
    edges: list[float]
    """The predictions at which one group ends and the next begins. For a forecast, the numbers of steps ahead."""
    low: list[float]
    high: list[float]

    @classmethod
    def learn(cls, level: float, truth: Any, predicted: Any) -> "Interval":
        return cls.learn_errors(level, predicted, truth - predicted)

    @classmethod
    def learn_errors(cls, level: float, by: Any, errors: Any) -> "Interval":
        """The range of the errors of rows that are alike in `by`."""
        import numpy as np

        # A hundred errors tell the outer ones well enough.
        groups = min(max(len(errors) // 100, 1), 10)
        edges = np.unique(np.quantile(by, np.linspace(0, 1, groups + 1)[1:-1]))
        group = np.searchsorted(edges, by)
        low, high = [], []
        for number in range(len(edges) + 1):
            own = np.sort(errors[group == number] if (group == number).any() else errors)
            # One place further out than the plain quantile, because the next row is none of these.
            place = int((len(own) + 1) * (1 - level) / 2)
            low.append(min(float(own[max(place - 1, 0)]), 0.0))
            high.append(max(float(own[min(len(own) - place, len(own) - 1)]), 0.0))
        return cls(level=level, edges=edges.tolist(), low=low, high=high)

    def around(self, predicted: Any) -> tuple[Any, Any]:
        """The lower and the upper end for each prediction."""
        low, high = self.offsets(predicted)
        return predicted + low, predicted + high

    def offsets(self, by: Any) -> tuple[Any, Any]:
        """How far both ends are away from the prediction."""
        import numpy as np

        group = np.searchsorted(self.edges, by)
        return np.take(self.low, group), np.take(self.high, group)
