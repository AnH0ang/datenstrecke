from datetime import datetime
from typing import Any, Literal, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.learning.counterfactuals import Search
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.moments import moment_shown
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.questions.base import BaseTrial, model_open
from datenstrecke.engine.workspace import Workspace


class Counterfactual(BaseTrial):
    """What is the smallest change of this row after which the model says something else?"""

    type: Literal["counterfactual"] = "counterfactual"
    outcome: str | None = Field(default=None, description="Of a classifier: the class that is wanted")
    min: float | None = Field(default=None, description="Of a regression: the smallest value that is wanted")
    max: float | None = None
    fixed: list[str] = Field(default=[], description="Features that cannot be changed, such as an age")
    count: int = Field(default=3, ge=1, le=10)

    @model_validator(mode="after")
    def one_wish(self) -> Self:
        if self.outcome is None and self.min is None and self.max is None:
            raise ValueError("Say what is wanted: an outcome, or min or max")
        return self

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        model = model_open(workspace, self.node, self.fingerprint)
        if model.sample is None:
            raise StepError("This version was trained before changes could be searched. Train the model again")
        if self.outcome is not None and self.outcome not in map(str, model.classes):
            raise DefinitionError(f"The model never predicts {self.outcome}", field="outcome")
        row = model.matrix(self.frame(model))
        search = Search(
            row=row.row(0, named=True),
            sample=model.matrix(model.sample),
            wanted=lambda rows: self.wanted(model, rows),
            fixed=frozenset(self.fixed) & frozenset(model.features),
        )
        if self.wanted(model, row)[0]:
            return {"already": True, "found": []}
        found = search.run(self.count)
        outputs = model.outputs(pl.DataFrame(found, schema=row.schema)) if found else []
        # Of two classes the model gives the probability of the second one, and the first one has the rest.
        rest = model.paired and self.outcome is not None and self.outcome not in model.outcomes
        place = model.outcomes.index(self.outcome) if self.outcome in model.outcomes else 0
        return {
            "already": False,
            "found": [
                {
                    "changes": [
                        {
                            "feature": name,
                            "before": self.shown(model, name, search.row),
                            "after": self.shown(model, name, item),
                        }
                        for name in search.changed(item)
                    ],
                    "outcome": self.outcome or "",
                    "value": rounded(1 - values[place] if rest else values[place]),
                }
                for item, values in zip(found, outputs, strict=True)
            ],
        }

    def wanted(self, model: Model, rows: pl.DataFrame) -> list[bool]:
        said = model.labels(rows, self.threshold)
        if self.outcome is not None:
            return [str(value) == self.outcome for value in said]
        low = float("-inf") if self.min is None else self.min
        high = float("inf") if self.max is None else self.max
        return [low <= value <= high for value in said]

    def shown(self, model: Model, name: str, row: dict[str, Any]) -> Any:
        """A value in the type of the column: the model works with numbers where a person sees true or 3."""
        value, kind = row[name], type_parse(model.schema.get(name, "Float64"))
        if isinstance(value, datetime):
            return moment_shown(value, kind)
        if value is None or isinstance(value, str):
            return value
        return bool(value) if kind == pl.Boolean else int(value) if kind.is_integer() else rounded(value)
