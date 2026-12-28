"""The curves of an evaluation as drawings for a page without scripts, which also prints."""

import math
from dataclasses import dataclass, field
from typing import Literal

WIDTH, HEIGHT = 300, 200
"""Of the area between the axes."""


@dataclass(frozen=True)
class Spec:
    title: str
    hint: str
    across: str
    up: str
    kind: Literal["line", "dots", "bars"] = "line"
    unit: bool = False
    """Both axes go from 0 to 1."""
    diagonal: bool = False


PLOTS = {
    "roc": Spec("ROC curve", "The further above the diagonal, the better", "False positive rate",
                "True positive rate", unit=True, diagonal=True),
    "precision_recall": Spec("Precision and recall", "How precise the model stays as it finds more", "Recall",
                             "Precision", unit=True),
    "calibration": Spec("Calibration", "On the diagonal, a predicted 30% happens in 30% of cases", "Predicted",
                        "Observed", unit=True, diagonal=True),
    "gain": Spec("Cumulative gain", "How much of the class the most likely rows hold", "Share of the rows",
                 "Share of the class found", unit=True, diagonal=True),
    "actual_predicted": Spec("Actual and predicted", "On the diagonal, the prediction is exact", "Actual",
                             "Predicted", kind="dots", diagonal=True),
    "residual_density": Spec("Spread of the residuals", "A tail on one side means that the model errs that way",
                             "Actual minus predicted", "Share of the rows", kind="bars"),
}  # fmt: skip


@dataclass(frozen=True)
class Tick:
    place: float
    label: str


@dataclass(frozen=True)
class Drawing:
    """Everything in the coordinates of the drawing, so that the template only has to write it down."""

    spec: Spec
    path: str = ""
    dots: list[tuple[float, float]] = field(default_factory=list)
    bars: list[tuple[float, float, float]] = field(default_factory=list)
    """The left end, the top and the height of each."""
    bar_width: float = 0
    diagonal: tuple[float, float, float, float] | None = None
    across: list[Tick] = field(default_factory=list)
    up: list[Tick] = field(default_factory=list)


def curves_draw(curves: dict[str, list[list[float]]]) -> list[Drawing]:
    return [curve_draw(spec, curves[name]) for name, spec in PLOTS.items() if len(curves.get(name) or []) > 1]


def curve_draw(spec: Spec, points: list[list[float]]) -> Drawing:
    wide, high = [point[0] for point in points], [point[1] for point in points]
    left, right, bottom, top = min(wide), max(wide), min(high), max(high)
    if spec.unit:
        left, right, bottom, top = 0, 1, 0, 1
    elif spec.diagonal:
        # The diagonal only means something when both axes are the same.
        left = bottom = min(left, bottom)
        right = top = max(right, top)
    half = (right - left) / (len(points) - 1) / 2 if spec.kind == "bars" else 0
    if spec.kind == "bars":
        left, right, bottom = left - half, right + half, 0

    def x(value: float) -> float:
        return round((value - left) / ((right - left) or 1) * WIDTH, 1)

    def y(value: float) -> float:
        return round(HEIGHT - (value - bottom) / ((top - bottom) or 1) * HEIGHT, 1)

    placed = [(x(across), y(up)) for across, up, *_ in points]
    return Drawing(
        spec=spec,
        path="M" + "L".join(f"{across} {up}" for across, up in placed) if spec.kind == "line" else "",
        dots=placed if spec.kind == "dots" else [],
        bars=[(x(point[0] - half), up, round(HEIGHT - up, 1)) for point, (_, up) in zip(points, placed, strict=True)]
        if spec.kind == "bars"
        else [],
        bar_width=max(round(x(left + 2 * half) - 1.5, 1), 1),
        diagonal=(x(max(left, bottom)), y(max(left, bottom)), x(min(right, top)), y(min(right, top)))
        if spec.diagonal
        else None,
        across=[Tick(x(value), f"{value:.10g}") for value in ticks(left, right)],
        up=[Tick(y(value), f"{value:.10g}") for value in ticks(bottom, top)],
    )


def ticks(low: float, high: float) -> list[float]:
    """Three to six round numbers between both ends."""
    if low == high:
        return [low]
    size = 10 ** math.floor(math.log10((high - low) / 3))
    step = next(size * part for part in (1, 2, 5, 10) if (high - low) / (size * part) <= 6)
    return [
        round(place * step, 10) for place in range(math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9) + 1)
    ]
