from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning import confusion_compute, curves_compute, importance_compute, model_measure
from datenstrecke.engine.nodes.base import EagerNode, Execution, Kind, Outcome, Reference, Report


class Evaluate(EagerNode):
    """Measures a model on labelled rows."""

    type: Literal["evaluate"] = "evaluate"
    model: Reference = Field(description="The model to measure")
    input: Reference = Field(description="Rows with the true label")

    def references(self) -> dict[str, str]:
        return {"model": self.model, "self": self.input}

    def expects(self, local: str) -> Kind:
        return "model" if local == "model" else "dataset"

    def run(self, execution: Execution) -> Outcome:
        model = execution.models["model"]
        frame = execution.frames["self"].collect()
        if model.target not in frame.columns:
            raise StepError(f"The input has no column {model.target}, which the model predicts")
        frame = frame.filter(pl.col(model.target).is_not_null())
        if frame.is_empty():
            raise StepError(f"No row has a value in {model.target}")
        metrics = model_measure(model, frame)
        report = Report(
            curves=curves_compute(model, frame),
            confusion=confusion_compute(model, frame),
            importance=importance_compute(model),
        )
        if model.manifest:
            execution.tracker.evaluation_log(model.manifest, execution.node, metrics, model.predict(frame))
        table = pl.DataFrame({"metric": list(metrics), "value": list(metrics.values())})
        return Outcome(frame=table, metrics=metrics, report=report)
