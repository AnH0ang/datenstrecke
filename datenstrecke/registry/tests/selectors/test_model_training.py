import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.registry.selectors.training import model_notebook_get, model_training_get
from datenstrecke.registry.tests.factories import ModelFactory

pytestmark = pytest.mark.django_db


def test_a_version_from_before_there_was_a_leaderboard():
    snapshot = ModelFactory()
    values = {"project": snapshot.project, "node": snapshot.node, "fingerprint": snapshot.fingerprint}
    training = model_training_get(**values)
    assert (training.metric, training.minimize, training.leaderboard) == ("auc", False, [])
    snapshot.manifest["model"] |= {"uri": "", "run_id": "", "task": "classification", "target": "y", "features": []}
    snapshot.save()
    with pytest.raises(ApplicationError, match="before notebooks were written"):
        model_notebook_get(**values)


def test_metrics_come_in_the_order_in_which_people_read_them():
    entry = {"name": "knn", "metrics": {"accuracy": 0.8, "auc": 0.9, "f1": 0.7}}
    snapshot = ModelFactory()
    snapshot.manifest["report"] = {"folds": [entry["metrics"]], "leaderboard": [entry]}
    snapshot.save()
    training = model_training_get(project=snapshot.project, node=snapshot.node, fingerprint=snapshot.fingerprint)
    assert list(training.folds[0]) == list(training.leaderboard[0]["metrics"]) == ["auc", "f1", "accuracy"]
