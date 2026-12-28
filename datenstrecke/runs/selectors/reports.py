from typing import Any


def report_shown(*, report: dict[str, Any] | None, granted: bool) -> dict[str, Any] | None:
    """The report of a snapshot. A forecast draws the values of the data, which takes the scope for rows."""
    forecast = (report or {}).get("forecast")
    if granted or not report or not forecast:
        return report
    return {**report, "forecast": {**forecast, "lines": [], "scores": []}}
