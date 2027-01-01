from dataclasses import asdict, dataclass
from typing import Any

from datenstrecke.learning.forecasting.forecasters import ForecasterName


@dataclass(frozen=True)
class Preset:
    label: str
    hint: str
    algorithms: list[ForecasterName]
    trials: int = 0
    blend: bool = False


PRESETS = {
    "quick": Preset(
        "Quick",
        "Two algorithms that learn from all series, against the last season. A first answer in seconds",
        ["seasonal_naive", "linear", "lightgbm"],
    ),
    "statistical": Preset(
        "Statistical",
        "What has been used for decades. Each series is looked at alone, so no other column counts",
        ["seasonal_naive", "ets", "arima", "theta", "croston"],
    ),
    "best": Preset(
        "Best",
        "Every algorithm with a search, and the best three together. This can take long",
        [
            "seasonal_naive", "ets", "arima", "theta", "croston", "linear", "random_forest", "lightgbm", "xgboost",
            "catboost",
        ],
        trials=10,
        blend=True,
    ),
}  # fmt: skip


def preset_options() -> list[Any]:
    return [{"value": name, **asdict(preset)} for name, preset in PRESETS.items()]
