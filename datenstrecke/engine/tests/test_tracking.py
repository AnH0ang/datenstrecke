"""The workspace that a project has in MLflow."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import mlflow
import pytest
from mlflow.exceptions import MlflowException
from mlflow.protos.databricks_pb2 import PERMISSION_DENIED
from mlflow.utils.workspace_context import get_request_workspace

from datenstrecke.engine.tracking import Tracker


@pytest.fixture
def tracker(tmp_path: Path) -> Iterator[Tracker]:
    """A project that MLflow does not know yet. MLflow keeps the workspace for the process, so it is unset again."""
    yield replace(Tracker.local(tmp_path), workspace="shop")
    mlflow.set_workspace(None)


def test_a_workspace_that_another_model_creates_first(tracker: Tracker, monkeypatch: pytest.MonkeyPatch) -> None:
    listed = mlflow.list_workspaces

    def list_too_early() -> list[Any]:
        found = listed()
        mlflow.create_workspace("shop")
        return found

    monkeypatch.setattr(mlflow, "list_workspaces", list_too_early)
    tracker.connect()
    assert get_request_workspace() == "shop"


def test_another_error_of_a_new_workspace_is_raised(tracker: Tracker, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(name: str) -> None:
        raise MlflowException(f"Nobody may create {name}", PERMISSION_DENIED)

    monkeypatch.setattr(mlflow, "create_workspace", refuse)
    with pytest.raises(MlflowException, match="Nobody may create shop"):
        tracker.connect()
