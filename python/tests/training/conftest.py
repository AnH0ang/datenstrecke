"""Training in the process of the tests. A build of the whole program takes a hundred times as long."""

import shutil
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import polars as pl
import pytest
import yaml

from datenstrecke import worker
from datenstrecke.context import Context
from datenstrecke.errand import Errand
from datenstrecke.errors import DefinitionError
from datenstrecke.learning.model import ModelManifest
from datenstrecke.tracking import Tracker
from datenstrecke.training import BaseTrain, Evaluate
from tests.conftest import LAB_ROWS

type Learn = Callable[..., dict[str, Any]]
type Checked = Callable[[str], tuple[str, str]]


@pytest.fixture(scope="session")
def tracker(mlflow_empty: Path, tmp_path_factory: pytest.TempPathFactory) -> Tracker:
    folder = tmp_path_factory.mktemp("tracking") / "mlflow"
    shutil.copytree(mlflow_empty, folder)
    return Tracker.local(folder)


@pytest.fixture
def learn(tracker: Tracker, tmp_path: Path) -> Learn:
    """Fits the model `m` as the worker does. The settings are those of a transform, and the answer is its manifest."""

    def run(settings: str, rows: pl.DataFrame = LAB_ROWS, **others: pl.DataFrame) -> dict[str, Any]:
        given = {**yaml.safe_load(f"{{{settings}}}"), "outputs": {"model": "m"}}
        frames = {name: frame.lazy() for name, frame in {"data": rows, **others}.items()}
        context = Context(date(2026, 12, 26), "dev", root=tmp_path)
        tags = {"datenstrecke.input": "lab@abc"}
        return BaseTrain.parse(given).run(Errand("train", given, context, frames, tracker=tracker, tags=tags)).value

    return run


@pytest.fixture
def evaluate(tracker: Tracker, tmp_path: Path) -> Learn:
    """Measures what `learn` has found. The settings are those of an evaluate transform."""

    def run(found: dict[str, Any], settings: str = "", rows: pl.DataFrame = LAB_ROWS) -> dict[str, Any]:
        given = {**yaml.safe_load(f"{{{settings}}}"), "outputs": {"evaluation": "e"}}
        model = tracker.model_load(ModelManifest.model_validate(found["model"]), found["metrics"], rows)
        context = Context(date(2026, 12, 26), "dev", root=tmp_path)
        errand = Errand("evaluate", given, context, {"data": rows.lazy()}, {"model": model}, tracker)
        return Evaluate.model_validate(given).run(errand).value

    return run


@pytest.fixture
def checked(tmp_path: Path) -> Checked:
    """The field and the message of what is wrong with the settings of a transform that trains."""

    def run(settings: str) -> tuple[str, str]:
        context = Context(date(2026, 12, 26), "dev", root=tmp_path)
        with pytest.raises(DefinitionError) as caught:
            worker.settings(Errand("settings", yaml.safe_load(f"{{{settings}}}"), context))
        return caught.value.field, caught.value.message

    return run
