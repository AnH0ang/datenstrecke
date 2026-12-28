from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.learning.reasons import reasons_give
from datenstrecke.engine.questions.base import BaseQuestion, model_open, rows_open
from datenstrecke.engine.statistics import scalar
from datenstrecke.engine.workspace import Workspace


class Strangest(BaseQuestion):
    """Which of the rows that a detector of anomalies learned from are the most unlike the others, and why?"""

    type: Literal["strangest"] = "strangest"
    limit: int = Field(default=50, ge=1, le=200)

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        model = model_open(workspace, self.node, self.fingerprint)
        if model.manifest is None or model.task != "anomalies":
            raise StepError(f"{self.node} gives no score to a row. A train_anomalies transform makes a model that does")
        dataset, _, fingerprint = model.manifest.trained_on.partition("@")
        frame = rows_open(workspace, dataset, fingerprint)
        if frame is None:
            raise StepError("The rows that this version learned from are gone. Train it again to see them")
        scored = frame.with_columns(pl.Series("__score", model.outputs(frame)[:, 0]))
        chosen = scored.sort("__score", descending=True).head(self.limit)
        rows, scores = chosen.drop("__score"), chosen["__score"]
        reasons = [] if model.sample is None else reasons_give(model, rows, 3).to_list()
        return {
            "total": frame.height,
            "marked": (scored["__score"] > model.limit).sum(),
            "columns": [{"name": name, "type": str(dtype)} for name, dtype in rows.schema.items()],
            "features": model.features,
            "rows": [
                {
                    "values": {name: scalar(value) for name, value in row.items()},
                    "score": rounded(scores[index]),
                    "marked": scores[index] > model.limit,
                    "reasons": reasons[index] if reasons else [],
                }
                for index, row in enumerate(rows.iter_rows(named=True))
            ],
        }
