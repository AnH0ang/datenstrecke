import factory

from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.tests.factories import SnapshotFactory


class ModelFactory(SnapshotFactory):
    """A snapshot of a trained model."""

    node = "churn_model"
    kind = Snapshot.Kind.MODEL
    manifest = factory.LazyFunction(
        lambda: {
            "metrics": {"f1": 0.7, "auc": 0.9},
            "model": {"version": "3", "metric": "auc", "trained_on": "train@f0", "lock": "abc"},
            "output": None,
            "report": {"importance": [["age", 0.6]]},
        }
    )
