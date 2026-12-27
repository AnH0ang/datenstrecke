from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject

PERFECT = frozenset({"roc_auc", "average_precision", "f1", "accuracy", "balanced_accuracy", "mcc", "r2"})
"""The metrics that no honest model brings to 1."""


class Leakage(BaseWarning):
    """A column that is only known once the answer is known makes a model look perfect and fail in use."""

    code = "leakage"

    def find(self, subject: Subject) -> str | None:
        strongest = max(subject.weights, key=lambda name: subject.weights[name], default="")
        value = subject.metrics.get(subject.metric, 0)
        if subject.metric in PERFECT and value >= 0.995:
            hint = f", starting with {strongest}" if strongest else ""
            return (
                f"{subject.metric} is {value:.3f}, which is too good for most data. "
                f"Check whether a feature is only known after the outcome{hint}"
            )
        if len(subject.model.features) > 2 and subject.weights.get(strongest, 0) > 0.8:
            return (
                f"The model depends almost only on {strongest}. "
                "Make sure that its value is known before the outcome, and does not follow from it"
            )
        return None
