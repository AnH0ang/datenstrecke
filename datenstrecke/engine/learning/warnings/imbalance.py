from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class Imbalance(BaseWarning):
    code = "imbalance"

    def find(self, subject: Subject) -> str | None:
        if subject.model.task == "regression":
            return None
        shares = {label: float((subject.answers.truth == label).mean()) for label in subject.model.classes}
        rarest = min(shares, key=lambda label: shares[label])
        if shares[rarest] >= 0.05:
            return None
        return (
            f"Only {shares[rarest]:.1%} of the rows are {rarest}. The accuracy says little then. "
            "Compare versions by average_precision or f1, or give rare classes more weight with `balance`"
        )
