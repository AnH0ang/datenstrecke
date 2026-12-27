from datenstrecke.engine.learning.metrics import SHARES
from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class Shifted(BaseWarning):
    code = "shifted"

    def find(self, subject: Subject) -> str | None:
        now, before = subject.metrics.get(subject.metric), subject.before.get(subject.metric)
        if subject.learned is not None or subject.metric not in SHARES:
            return None
        if now is None or before is None or before - now < 0.1:
            return None
        return (
            f"{subject.metric} is {now:.3f} here and was {before:.3f} when the model was validated. "
            "These rows are different from the ones it learned from"
        )
