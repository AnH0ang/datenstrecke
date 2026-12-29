"""The engine in Rust has lists of its own of what can be learned. They say the same as the code here."""

import json
from dataclasses import asdict
from typing import Any, get_args

import pytest

from datenstrecke.learning.algorithms import BY_ESTIMATOR, Task, algorithm_options, estimator_options
from datenstrecke.learning.balance import Balance
from datenstrecke.learning.calibration import Calibration
from datenstrecke.learning.metrics import LATER, METRICS
from datenstrecke.learning.monotonic import Direction
from datenstrecke.learning.recipe import Ensemble
from datenstrecke.training.train_auto import PRESETS
from tests.conftest import LAB, ROOT, Folder

OPTIONS = json.loads((ROOT / "crates/engine/src/learning/options.json").read_text())
KNOWN: dict[str, list[Any]] = {
    "estimators": estimator_options(),
    "algorithms": algorithm_options(),
    "presets": [{"value": name, **asdict(preset)} for name, preset in PRESETS.items()],
    "metrics": [name for name in METRICS if name not in LATER],
    "examples": list(BY_ESTIMATOR),
}


def test_no_list_of_the_engine_is_unknown_here() -> None:
    assert set(OPTIONS) == set(KNOWN)


@pytest.mark.parametrize("name", KNOWN)
def test_the_engine_offers_what_can_be_learned(name: str) -> None:
    assert OPTIONS[name] == json.loads(json.dumps(KNOWN[name]))


@pytest.mark.parametrize(
    ("setting", "known"),
    [
        ("balance: zzz", get_args(Balance.__value__)),
        ("calibrate: zzz", get_args(Calibration.__value__)),
        ("monotonic: {x: zzz}", get_args(Direction.__value__)),
        ("task: zzz", get_args(Task.__value__)),
        ("preset: zzz", [*PRESETS]),
        ("ensemble: zzz", ["none", *get_args(Ensemble.__value__)]),
    ],
)
def test_the_engine_takes_the_same_settings(lab: Folder, setting: str, known: list[str]) -> None:
    """Of a value that it does not know, the engine says which ones it takes."""
    wired = "inputs: {data: lab}, outputs: {model: m}"
    lab.write("flows/main.yaml", LAB + f"  fit: {{type: train_auto, {wired}, target: ok, {setting}}}\n")
    [(_, message)] = lab.problems()
    listed = message.removeprefix("zzz is unknown. Use one of: ").split(", ")
    # A setting that may be empty also takes null.
    assert [name for name in listed if name != "null"] == list(known)
