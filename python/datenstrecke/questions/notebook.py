from typing import Any, Literal

from datenstrecke.errand import Errand
from datenstrecke.learning.notebook import notebook_write
from datenstrecke.questions.base import BaseQuestion


class WriteNotebook(BaseQuestion):
    """How was this version trained, as a notebook that trains it again?"""

    type: Literal["notebook"] = "notebook"
    name: str
    """What the notebook calls the model."""

    def answer(self, errand: Errand) -> Any:
        manifest = errand.models["model"].manifest
        assert manifest
        return notebook_write(self.name, manifest)
