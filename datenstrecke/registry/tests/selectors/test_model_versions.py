from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.registry.selectors.versions import model_version_get, model_version_list
from datenstrecke.registry.tests.factories import EvaluationFactory, ModelFactory
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.tests.factories import CheckResultFactory, PointerFactory, RunFactory, SnapshotFactory

pytestmark = pytest.mark.django_db


def test_versions_come_with_what_is_known_about_them():
    project, now = ProjectFactory(), timezone.now()
    old = ModelFactory(project=project, built_at=now - timedelta(days=1))
    new = ModelFactory(project=project, built_at=now)
    for environment in ("work", "prod"):
        PointerFactory(snapshot=old, environment=environment)
    CheckResultFactory(run=RunFactory(project=project), node=old.node, fingerprint=old.fingerprint)
    manifest = {"parts": {"inputs": {"model": old.fingerprint}}, "metrics": {}, "model": None}
    SnapshotFactory(project=project, node="scores", kind=Snapshot.Kind.EVALUATION, manifest=manifest)

    first, second = model_version_list(project=project, node="churn_model")
    assert (first.snapshot, first.environments, first.checks, first.evaluations) == (new, [], [], [])
    assert (second.snapshot, second.environments, len(second.checks)) == (old, ["prod", "work"], 1)
    assert [evaluation.node for evaluation in second.evaluations] == ["scores"]
    assert (second.importance, second.lock) == ([["age", 0.6]], "abc")
    assert list(second.snapshot.metrics) == ["auc", "f1"]


def test_only_models_have_versions():
    table = SnapshotFactory()
    assert model_version_list(project=table.project, node=table.node) == []
    with pytest.raises(NotFoundError):
        model_version_get(project=table.project, node=table.node, fingerprint=table.fingerprint)


def test_less_of_some_metrics_is_better():
    snapshot = ModelFactory()
    snapshot.manifest["metrics"] = {"cost": 1.0, "accuracy": 0.8, "log_loss": 0.4}
    snapshot.manifest["model"] |= {"metric": "cost", "minimize": True}
    snapshot.save()
    [version] = model_version_list(project=snapshot.project, node=snapshot.node)
    assert (version.minimized, version.estimators) == (["cost", "log_loss"], [])


def test_an_evaluation_says_of_which_metrics_less_is_better():
    model = ModelFactory()
    old, new = EvaluationFactory(model=model), EvaluationFactory(model=model)
    for snapshot in (old, new):
        snapshot.manifest["metrics"] = {"accuracy": 0.8, "cost": 5.0, "log_loss": 0.4}
    new.manifest["report"]["minimized"] = ["cost", "log_loss"]
    for snapshot in (old, new):
        snapshot.save()
    [version] = model_version_list(project=model.project, node=model.node)
    found = {evaluation.fingerprint: evaluation.minimized for evaluation in version.evaluations}
    # The older one is from before a function of the project could be named.
    assert found == {old.fingerprint: ["log_loss"], new.fingerprint: ["cost", "log_loss"]}


def test_an_evaluation_says_whether_it_measured_recorded_predictions():
    model = ModelFactory()
    old, held_out, recorded = (EvaluationFactory(model=model, node=node) for node in ("old", "held_out", "recorded"))
    held_out.manifest["report"]["recorded"] = False
    recorded.manifest["report"]["recorded"] = True
    for snapshot in (held_out, recorded):
        snapshot.save()
    [version] = model_version_list(project=model.project, node=model.node)
    found = {evaluation.node: evaluation.recorded for evaluation in version.evaluations}
    # The older one is from before predictions could be recorded.
    assert found == {old.node: False, "held_out": False, "recorded": True}
