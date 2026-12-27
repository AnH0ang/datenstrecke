from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class NoSkill(BaseWarning):
    code = "no_skill"

    def find(self, subject: Subject) -> str | None:
        metrics, judged = subject.metrics, subject.judged
        if subject.model.task == "regression":
            useless = metrics.get("r2", 1) <= 0.02
            guess = "the average"
        elif "roc_auc" in metrics:
            useless = metrics["roc_auc"] <= 0.52
            guess = "chance"
        else:
            most = max(float((judged.truth == label).mean()) for label in judged.classes)
            useless = metrics["accuracy"] <= most
            guess = "always saying the most frequent class"
        return f"The model is no better than {guess}. Its features say nothing about the target" if useless else None
