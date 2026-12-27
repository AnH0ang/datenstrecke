from datenstrecke.engine.learning.metrics import SHARES
from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class Overfitting(BaseWarning):
    code = "overfitting"

    def find(self, subject: Subject) -> str | None:
        now, before = subject.metrics.get(subject.metric), subject.before.get(subject.metric)
        if subject.learned is None or subject.metric not in SHARES:
            return None
        if now is None or before is None or before - now < 0.1:
            return None
        return (
            f"{subject.metric} is {before:.3f} on the rows that the model learned from and {now:.3f} on others. "
            "It has learned some of them by heart. Give it more rows, fewer features or a simpler shape"
        )
