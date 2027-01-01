from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.core.exceptions import StepError
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.numbers import rounded
from datenstrecke.learning.reasons import reasons_give
from datenstrecke.registry.questions.base import BaseQuestion
from datenstrecke.registry.questions.opening import evaluated_model, evaluated_rows
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.statistics import scalar


class ShowRows(BaseQuestion):
    """Which rows of an evaluation are behind a cell of the confusion matrix, or are predicted the worst?"""

    type: Literal["rows"] = "rows"
    actual: str | None = Field(default=None, description="The true class. Empty is any")
    predicted: str | None = Field(default=None, description="The predicted class. Empty is any")
    threshold: float | None = Field(default=None, gt=0, lt=1)
    limit: int = Field(default=50, ge=1, le=200)

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        manifest = workspace.store.manifest_get(self.node, self.fingerprint)
        if manifest is None:
            raise StepError(f"This snapshot of {self.node} is not there any more")
        model, (_, frame) = evaluated_model(workspace, manifest), evaluated_rows(workspace, manifest)
        frame = frame.filter(pl.col(model.target).is_not_null())
        recorded = manifest.report is not None and manifest.report.recorded
        answers = (Answers.read if recorded else Answers.of)(model, frame, self.threshold)
        # A row whose prediction got lost was not measured.
        frame = answers.rows.select(frame.columns)
        found = pl.DataFrame({"actual": answers.truth, "predicted": answers.predicted, "place": range(frame.height)})
        for name, wanted in {"actual": self.actual, "predicted": self.predicted}.items():
            if wanted is not None:
                found = found.filter(pl.Series([str(value) == wanted for value in found[name]], dtype=pl.Boolean))
        found = found.with_columns(pl.Series("off", self.off(answers)[found["place"].to_numpy()], dtype=pl.Float64))
        chosen = found.sort("off", descending=True).head(self.limit)
        rows = frame[chosen["place"]]
        # A forecast is about a whole series, so a single row has no reasons.
        known = model.sample is not None and all(name in rows.columns for name in model.features)
        explained = known and not model.timeline and not rows.is_empty()
        reasons = reasons_give(model, rows, 3).to_list() if explained else []
        outputs = answers.outputs[chosen["place"].to_numpy()] if rows.height else []
        return {
            "total": found.height,
            "columns": [{"name": name, "type": str(dtype)} for name, dtype in rows.schema.items()],
            "target": model.target,
            "features": model.features,
            "outcomes": model.outcomes,
            "rows": [
                {
                    "values": {name: scalar(value) for name, value in row.items()},
                    "actual": scalar(chosen["actual"][index]),
                    "predicted": scalar(chosen["predicted"][index]),
                    "outputs": [rounded(value) for value in outputs[index]],
                    "reasons": reasons[index] if reasons else [],
                }
                for index, row in enumerate(rows.iter_rows(named=True))
            ],
        }

    def off(self, answers: Answers) -> Any:
        """How far a prediction is from the truth: the error, or the probability that the true class did not get."""
        import numpy

        if answers.scores is None:
            return answers.wrong.astype(float)
        places = {label: place for place, label in enumerate(answers.model.classes)}
        truth = numpy.array([places.get(value, 0) for value in answers.truth.tolist()])
        return 1 - answers.scores[numpy.arange(len(truth)), truth]
