from typing import ClassVar, Literal

import polars as pl

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.learning.metrics import model_measure
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.learning.report import model_report
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import DATA, Port

EVALUATION = "evaluation"


class Evaluate(BaseTransform):
    """Measures a model on labelled rows."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port()}
    gives: ClassVar[dict[str, Kind]] = {EVALUATION: "evaluation"}

    type: Literal["evaluate"] = "evaluate"

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        model = trial.models.get("model")
        if model and model.target not in trial.frames[DATA].collect_schema():
            message = f"The input has no column {model.target}, which the model predicts"
            raise DefinitionError(message, field=f"inputs.{DATA}")
        return {EVALUATION: pl.LazyFrame(schema={"metric": pl.String, "value": pl.Float64})}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        model = execution.context.models["model"]
        frame = execution.frames[DATA].filter(pl.col(model.target).is_not_null()).collect()
        if frame.is_empty():
            raise StepError(f"No row has a value in {model.target}")
        metrics = model_measure(model, frame)
        execution.tracker.evaluation_log(model.manifest, self.outputs[EVALUATION], metrics, model.predict(frame))
        table = pl.LazyFrame({"metric": list(metrics), "value": list(metrics.values())})
        return {EVALUATION: Outcome(table, metrics=metrics, report=model_report(model, frame))}
