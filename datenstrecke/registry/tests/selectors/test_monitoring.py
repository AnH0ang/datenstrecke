from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.registry.selectors.monitoring import model_drift_list, model_quality_list
from datenstrecke.registry.services import questions
from datenstrecke.registry.tests.factories import ModelFactory
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.tests.factories import CheckResultFactory, PointerFactory, RunFactory, SnapshotFactory

pytestmark = pytest.mark.django_db

FLOW = """\
datasets:
  people: {connection: files, path: people.parquet, stored: true}
  features:
    checks:
      - drift: {against: churn_model}
transforms:
  prepare: {type: query, inputs: {data: people}, outputs: {data: features}, ops: [{filter: age > 0}]}
  fit: {type: train, inputs: {data: features}, outputs: {model: churn_model}, target: churned, estimator: a.B}
  score: {type: predict, inputs: {model: churn_model, data: features}, outputs: {data: scores}}
  measure: {type: evaluate, inputs: {model: churn_model, data: people}, outputs: {evaluation: held_out}}
  look_back:
    type: evaluate
    inputs: {model: churn_model, data: scores}
    outputs: {evaluation: came_true}
    recorded: true
"""


@pytest.fixture
def watched(shop, owner):
    file = FileWrite(path="flows/model.yaml", content=FLOW, base_hash=None)
    commit_create(project=shop, branch="work", message="Add a model", files=[file], actor=owner)
    return shop


def snapshot(project, node, days=0, **values):
    """A snapshot from before the store kept a history."""
    built_at = timezone.now() - timedelta(days=days)
    found = SnapshotFactory.build(project=project, node=node, built_at=built_at)
    manifest = {
        "node": node, "type": "predict", "fingerprint": found.fingerprint,
        "parts": {"inputs": {}}, "created_at": str(built_at),
        "output": {"file": "a", "rows": 5, "size": 1, "columns": [
            {"name": "probability", "type": "Float64", "nulls": 0, "mean": 0.25},
            {"name": "age", "type": "Int64", "nulls": 0, "mean": 40},
        ]},
        "metrics": {}, "model": None, **values,
    }  # fmt: skip
    kind = Snapshot.Kind.EVALUATION if manifest["metrics"] else Snapshot.Kind.TABLE
    return SnapshotFactory(
        project=project, node=node, kind=kind, fingerprint=found.fingerprint, built_at=built_at, manifest=manifest
    )


def test_what_has_a_check_comes_first_and_what_was_not_scored_has_no_version(watched):
    model = ModelFactory(project=watched)
    inputs = {"parts": {"inputs": {"churn_model": model.fingerprint}}}
    PointerFactory(snapshot=snapshot(watched, "scores", **inputs))
    PointerFactory(snapshot=snapshot(watched, "features"))
    features, scores = model_drift_list(project=watched, environment="work", node="churn_model")
    assert (features.node, features.checked, scores.node, scores.checked) == ("features", True, "scores", False)
    (build,) = scores.builds
    # A build that is in no history is shown as far as its snapshot knows it.
    assert (build.version, build.rows, build.columns, build.averages) == ("3", 5, [], {"probability": 0.25})
    assert (build.kept, features.builds[0].version, features.builds[0].averages) == (True, "", {})
    assert model_drift_list(project=watched, environment="prod", node="churn_model") == []


def test_what_was_said_before_comes_first_and_the_builds_are_in_order(watched):
    model = ModelFactory(project=watched)
    inputs = {"parts": {"inputs": {"churn_model": model.fingerprint}}, "report": {"rows": 80, "minimized": ["mae"]}}
    new = snapshot(watched, "held_out", days=1, metrics={"mae": 2.0}, **inputs)
    old = snapshot(watched, "held_out", days=9, metrics={"mae": 1.0}, **inputs)
    PointerFactory(snapshot=new)
    run = RunFactory(project=watched)
    run.nodes.create(
        node="measure", type="evaluate", outputs=["held_out"], position=0, action="build", fingerprint=old.fingerprint
    )
    CheckResultFactory(run=run, node="held_out", fingerprint=old.fingerprint, type="metric", status="failed")
    came_true, held_out = model_quality_list(project=watched, environment="work", node="churn_model")
    assert (came_true.node, came_true.recorded, came_true.builds) == ("came_true", True, [])
    assert [(item.record.metrics, item.rows, item.record.status) for item in held_out.builds] == [
        ({"mae": 1.0}, 80, "failed"), ({"mae": 2.0}, 80, "passed"),
    ]  # fmt: skip
    assert held_out.builds[0].record.minimized == ["mae"]


def test_predictions_are_measured_by_the_newest_evaluation_that_asked_the_model(watched, monkeypatch):
    asked = []
    monkeypatch.setattr(questions, "task_run", lambda **values: asked.append(values["question"]))
    model = ModelFactory(project=watched)
    inputs = {"parts": {"inputs": {"churn_model": model.fingerprint}}, "metrics": {"mae": 1.0}}
    snapshot(watched, "held_out", days=3, **inputs)
    held_out = snapshot(watched, "held_out", days=2, report={"rows": 9}, **inputs)
    snapshot(watched, "came_true", days=1, report={"rows": 9, "recorded": True}, **inputs)
    PointerFactory(snapshot=model)
    rows = snapshot(watched, "features")
    questions.drift_measure(project=watched, environment="work", node="churn_model", snapshot=rows)
    assert (asked[0]["model"], asked[0]["evaluation"]) == ("churn_model", ("held_out", held_out.fingerprint))
