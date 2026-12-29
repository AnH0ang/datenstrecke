from typing import Any, Literal

from pydantic import Field

from datenstrecke.errand import Errand
from datenstrecke.learning.trees import tree_read, trees_count
from datenstrecke.questions.base import BaseQuestion


class ShowTree(BaseQuestion):
    """What does one of the trees of the model decide?"""

    type: Literal["tree"] = "tree"
    number: int = Field(default=0, ge=0)
    depth: int = Field(default=4, ge=1, le=8)

    def answer(self, errand: Errand) -> dict[str, Any]:
        model = errand.models["model"]
        # A model without trees is no error: the Studio asks before it knows.
        total = trees_count(model)
        tree = tree_read(model, self.number, self.depth).model_dump(exclude={"total"}) if total else None
        return {"tree": tree, "total": total}
