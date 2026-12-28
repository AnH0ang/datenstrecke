from datenstrecke.engine.learning.features import RARE, features_lost
from datenstrecke.engine.learning.warnings.base import BaseWarning, Subject


class FreeText(BaseWarning):
    """A sentence is a category that no other row has. The usual encoding leaves nothing of it."""

    code = "free_text"

    def find(self, subject: Subject) -> str | None:
        recipe = subject.model.recipe
        if subject.learned is None or recipe is None or ":" in recipe.members[0].estimator:
            return None
        lost = features_lost(subject.learned, recipe.columns(subject.learned.schema))
        if not lost:
            return None
        return (
            f"The model learns nothing from {', '.join(lost)}: no value is in {RARE:.0%} of the rows. "
            "If these are texts, read them as `text`, so that their words count. Otherwise leave them out"
        )
