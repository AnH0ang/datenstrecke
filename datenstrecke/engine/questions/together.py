from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.pairs import pair_compute
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.workspace import Workspace

ROWS = 200
"""Every row is predicted once for each cell of the grid."""


class ShowTogether(BaseQuestion):
    """What does the model say when two features change at once?"""

    type: Literal["together"] = "together"
    features: tuple[str, str] = Field(description="Two features, the one across first")

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        model = model_open(workspace, self.node, self.fingerprint)
        if model.sample is None:
            raise StepError("This version was trained before its features could be tried. Train the model again")
        for name in self.features:
            if name not in model.features:
                raise DefinitionError(f"{name} is no feature of {self.node}", field="features")
        if len(set(self.features)) == 1:
            raise DefinitionError("Choose two different features", field="features")
        return pair_compute(model, sample_take(model.sample, ROWS), *self.features).model_dump()
