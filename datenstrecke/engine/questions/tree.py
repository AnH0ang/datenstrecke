from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.learning.trees import tree_read, trees_count
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.workspace import Workspace


class ShowTree(BaseQuestion):
    """What does one of the trees of the model decide?"""

    type: Literal["tree"] = "tree"
    number: int = Field(default=0, ge=0)
    depth: int = Field(default=4, ge=1, le=8)

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        model = model_open(workspace, self.node, self.fingerprint)
        # A model without trees is no error: the Studio asks before it knows.
        total = trees_count(model)
        return {"tree": tree_read(model, self.number, self.depth).model_dump() if total else None, "total": total}
