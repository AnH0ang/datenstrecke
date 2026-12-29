"""Numbers as a report keeps them: short enough to store thousands of them."""

from typing import Any


def rounded(value: Any) -> float:
    """Six digits, which is more than a plot or a table shows."""
    return float(f"{float(value):.6g}")


def curve(across: Any, *up: Any, points: int = 100) -> list[list[float]]:
    """About a hundred points of a curve, with its last one. Several lines share their place on the axis."""
    found = [[rounded(value) for value in point] for point in zip(across, *up, strict=True)]
    kept = found[:: max(len(found) // points, 1)]
    return kept if not found or kept[-1] == found[-1] else [*kept, found[-1]]


def shown(value: float) -> str:
    """A number inside a sentence: four digits, and never an exponent for a large one."""
    return f"{value:.0f}" if abs(value) >= 1000 else f"{value:.4g}"
