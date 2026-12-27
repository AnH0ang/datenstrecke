import factory

from datenstrecke.registry.models import ModelCard, ModelNote
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.tests.factories import SnapshotFactory


class ModelFactory(SnapshotFactory):
    """A snapshot of a trained model."""

    node = "churn_model"
    kind = Snapshot.Kind.MODEL
    manifest = factory.LazyFunction(
        lambda: {
            "metrics": {"f1": 0.7, "auc": 0.9},
            "model": {
                "version": "3",
                "metric": "auc",
                "task": "classification",
                "target": "churned",
                "features": ["age", "plan"],
                "schema_": {"age": "Int64", "plan": "String"},
                "classes": [False, True],
                "params": {"depth": 3},
                "trained_on": "train@f0",
                "run_id": "r1",
                "lock": "abc",
            },
            "output": None,
            "report": {"importance": [["age", 0.6]], "warnings": [{"code": "few_rows", "message": "Only 80 rows"}]},
        }
    )


class EvaluationFactory(SnapshotFactory):
    """`EvaluationFactory(model=…)` measured the version of that snapshot."""

    class Params:
        model = factory.SubFactory(ModelFactory)

    project = factory.SelfAttribute("model.project")  # pyrefly: ignore[bad-override]
    node = "evaluation"
    kind = Snapshot.Kind.EVALUATION
    manifest = factory.LazyAttribute(  # pyrefly: ignore[bad-override]
        lambda evaluation: {
            "parts": {"inputs": {evaluation.model.node: evaluation.model.fingerprint, "test": "t0"}},
            "metrics": {"profit": 4.5, "roc_auc": 0.8},
            "model": None,
            "report": {
                "metric": "roc_auc",
                "losses": [{"feature": "age", "loss": 0.21, "spread": 0.01}],
                "groups": [
                    {
                        "column": "country",
                        "groups": [{"value": "a|b", "rows": 30, "metrics": {"f1": 0.5, "roc_auc": 0.7}}],
                    }
                ],
                "fairness": [{"column": "sex", "outcome": "True", "measures": {"demographic_parity": 0.75}}],
                "warnings": [],
            },
        }
    )


class ModelNoteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ModelNote

    snapshot = factory.SubFactory(ModelFactory)
    text = "Trained after the price change"
    tags = ["spring"]


class ModelCardFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ModelCard

    node = "churn_model"
    purpose = "Whom to call"
