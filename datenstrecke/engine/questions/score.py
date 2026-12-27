from typing import Any, Literal

from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.learning.reasons import reasons_give
from datenstrecke.engine.questions.base import BaseTrial, model_open
from datenstrecke.engine.workspace import Workspace


class Score(BaseTrial):
    """What does the model say about this row, and why?"""

    type: Literal["score"] = "score"

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        model = model_open(workspace, self.node, self.fingerprint)
        frame = self.frame(model)
        said, outputs = model.labels(frame, self.threshold)[0], model.outputs(frame)[0]
        usual = None if model.sample is None else model.outputs(model.sample).mean(axis=0)
        return {
            "prediction": said.item() if hasattr(said, "item") else said,
            "outputs": [
                {
                    "outcome": outcome,
                    "value": rounded(outputs[index]),
                    "usual": None if usual is None else rounded(usual[index]),
                }
                for index, outcome in enumerate(model.outcomes)
            ],
            # One row is cheap, so its reasons are computed more precisely than those of a whole table.
            "reasons": [] if model.sample is None else reasons_give(model, frame, 10, orders=64)[0].to_list(),
        }
