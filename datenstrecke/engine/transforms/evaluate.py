from typing import ClassVar, Literal

import polars as pl

from datenstrecke.engine.data import Kind
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning import confusion_compute, curves_compute, importance_compute, model_measure
from datenstrecke.engine.transforms.base import DATA, EagerTransform, Execution, Outcome, Port, Report

EVALUATION = "evaluation"


class Evaluate(EagerTransform):
    """Measures a model on labelled rows."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port()}
    gives: ClassVar[dict[str, Kind]] = {EVALUATION: "evaluation"}

    type: Literal["evaluate"] = "evaluate"

    def run(self, execution: Execution) -> Outcome:
        model = execution.models["model"]
        frame = execution.frames[DATA].collect()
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
            name = execution.outputs[EVALUATION]
            execution.tracker.evaluation_log(model.manifest, name, metrics, model.predict(frame))
        table = pl.DataFrame({"metric": list(metrics), "value": list(metrics.values())})
        return Outcome(frame=table, metrics=metrics, report=report)
