from dataclasses import dataclass

import mlflow
import pytest
from django.conf import settings
from mlflow.store.artifact import artifact_repository_registry

from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.projects import project_create, project_delete
from datenstrecke.runs.models import Pointer, Run, Snapshot
from datenstrecke.runs.tests.utils import build

pytestmark = pytest.mark.django_db


@dataclass
class Files:
    """The files of an experiment in a store that writes down what it is asked to delete, and then fails."""

    uri: str
    deleted: list[str]

    def delete_artifacts(self) -> None:
        self.deleted.append(self.uri)
        raise OSError("The store is away")


def test_a_project_takes_its_runs_and_snapshots_along(shop, owner, inline, django_capture_on_commit_callbacks):
    build(shop, owner, inline)
    folder = shop.folder
    assert Pointer.objects.exists()
    with django_capture_on_commit_callbacks(execute=True):
        project_delete(project=shop)
    assert not any(model.objects.exists() for model in (Project, Snapshot, Pointer, Run))
    assert not repositories.repository_path(folder).exists()


def models(workspace):
    """The registered models of a workspace of MLflow. None if there is no such workspace."""
    mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
    if workspace not in {item.name for item in mlflow.list_workspaces()}:
        return None
    mlflow.set_workspace(workspace)
    return [model.name for model in mlflow.search_registered_models()]


def test_a_project_takes_its_models_along_and_no_others(
    shop, django_capture_on_commit_callbacks, monkeypatch, tmp_path
):
    # A server is started with it. Without a server, the client needs it too.
    monkeypatch.setenv("MLFLOW_ENABLE_WORKSPACES", "true")
    mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
    folder = shop.folder
    for workspace in ("shop-two", folder):
        mlflow.create_workspace(workspace, default_artifact_root=f"mlflow-artifacts:/workspaces/{workspace}")
        mlflow.set_workspace(workspace)
        mlflow.MlflowClient().create_registered_model("churn_model")
        mlflow.create_experiment("churn_model")
    # Whoever can open MLflow can send the files of a workspace somewhere else.
    mlflow.update_workspace(folder, default_artifact_root=tmp_path.as_uri())
    mlflow.create_experiment("stray")
    deleted = []
    monkeypatch.setattr(artifact_repository_registry, "get_artifact_repository", lambda uri: Files(uri, deleted))
    with django_capture_on_commit_callbacks(execute=True):
        project_delete(project=shop)
    assert (models(folder), models("shop-two")) == (None, ["churn_model"])
    assert deleted == [f"mlflow-artifacts:/workspaces/{folder}/2"]


def test_a_project_is_deleted_without_mlflow(shop, django_capture_on_commit_callbacks, monkeypatch, settings):
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    settings.MLFLOW_TRACKING_URI = "http://127.0.0.1:9"
    folder = shop.folder
    with django_capture_on_commit_callbacks(execute=True):
        project_delete(project=shop)
    assert not Project.objects.exists()
    assert not repositories.repository_path(folder).exists()


def test_a_name_that_is_free_again_leads_to_nothing_of_the_last_project(shop, owner):
    left = shop.data_folder / "uploads/customers.csv"
    left.parent.mkdir(parents=True, exist_ok=True)
    left.write_text("id")
    Project.objects.filter(id=shop.id).delete()
    again = project_create(slug="shop", actor=owner)
    assert again.folder != shop.folder
    assert not (again.data_folder / "uploads/customers.csv").exists()


def test_a_project_from_before_keeps_its_folders(shop):
    shop.named_folder = "shop"
    assert (shop.folder, shop.data_folder.name) == ("shop", "shop")
