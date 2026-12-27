from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.learning.reasons import reasons_give
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.statistics import scalar
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.workspace import Workspace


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
        model, frame = self.inputs(workspace, manifest)
        frame = frame.filter(pl.col(model.target).is_not_null())
        answers = Answers.of(model, frame, self.threshold)
        found = pl.DataFrame({"actual": answers.truth, "predicted": answers.predicted, "place": range(frame.height)})
        for name, wanted in {"actual": self.actual, "predicted": self.predicted}.items():
            if wanted is not None:
                found = found.filter(pl.Series([str(value) == wanted for value in found[name]], dtype=pl.Boolean))
        found = found.with_columns(pl.Series("off", self.off(answers)[found["place"].to_numpy()], dtype=pl.Float64))
        chosen = found.sort("off", descending=True).head(self.limit)
        rows = frame[chosen["place"]]
        reasons = [] if model.sample is None or rows.is_empty() else reasons_give(model, rows, 3).to_list()
        outputs = model.outputs(rows) if rows.height else []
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
        import numpy as np

        if answers.scores is None:
            return answers.wrong.astype(float)
        places = {label: place for place, label in enumerate(answers.model.classes)}
        truth = np.array([places.get(value, 0) for value in answers.truth.tolist()])
        return 1 - answers.scores[np.arange(len(truth)), truth]

    def inputs(self, workspace: Workspace, manifest: Manifest) -> tuple[Model, pl.DataFrame]:
        """The very version and the very rows that were measured."""
        model, frame = None, None
        for dataset, fingerprint in manifest.parts.inputs.items():
            found = workspace.store.manifest_get(dataset, fingerprint)
            if found and found.model:
                model = model_open(workspace, dataset, fingerprint)
            elif found and found.output:
                frame = workspace.store.scan(found).collect()
            elif dataset in workspace.project.datasets:
                planned = plan_create(workspace, [dataset]).fingerprints()
                # A dataset without a snapshot is computed again, as long as it would still be the same.
                if planned.get(dataset) == fingerprint:
                    frame = workspace.under(planned).frame(dataset).collect()
        if model is None or frame is None:
            raise StepError("The rows of this evaluation are not there any more. Build it again to see them")
        return model, frame
