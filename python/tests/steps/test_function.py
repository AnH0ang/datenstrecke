"""What the text of a module says about its functions."""

from datenstrecke.steps.function import StepFunction, steps_describe

STEPS = '''\
from typing import TypedDict

import polars as pl
from sklearn.base import BaseEstimator

import datenstrecke as ds


class Parts(TypedDict):
    old: pl.LazyFrame
    new: "pl.DataFrame"
    note: str


def divide(orders: pl.LazyFrame, ctx: ds.Context, *, at: int, names: list[str] = ["a"], other=len) -> Parts:
    """Old and new orders.

    More about them.
    """


def fit(rows: pl.DataFrame, labels: pl.Series) -> BaseEstimator: ...


def score(rows: pl.DataFrame) -> float: ...


def loss(rows: pl.DataFrame) -> ds.Loss: ...


def double(orders: pl.LazyFrame) -> pl.LazyFrame: ...


def helper(value: float) -> float: ...


def untyped(orders): ...
'''


def described(text: str = STEPS) -> dict[str, StepFunction]:
    files = {"steps/orders.py": text, "tests/orders.py": text, "steps/broken.py": "def (", "flows/a.yaml": "a: 1"}
    return {name.removeprefix("steps.orders:"): step for name, step in steps_describe(files).items()}


def test_the_hints_say_what_a_function_is_for() -> None:
    steps = described()
    assert list(steps) == ["divide", "fit", "score", "loss", "double"]
    assert [name for name, step in steps.items() if step.trains] == ["fit"]
    assert [name for name, step in steps.items() if step.measures] == ["score", "loss"]
    assert [name for name, step in steps.items() if step.loss] == ["loss"]
    assert [name for name, step in steps.items() if step.lazy] == ["double"]


def test_the_ports_and_the_settings_of_a_function() -> None:
    divide = described()["divide"]
    assert (divide.inputs, divide.outputs, divide.ports) == (
        {"orders": "lazy"},
        {"old": "lazy", "new": "eager"},
        ["old", "new"],
    )
    assert (divide.context, divide.description, divide.file) == ("ctx", "Old and new orders.", "steps/orders.py")
    assert [(param.name, param.type, param.required, param.default) for param in divide.params] == [
        ("at", "int", True, None),
        ("names", "list[str]", False, ["a"]),
        ("other", "Any", False, None),
    ]
