from collections.abc import Mapping
from typing import ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import unset
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.learning.report import model_report
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import DATA, Port

EVALUATION = "evaluation"


class Evaluate(BaseTransform):
    """Measures a model on labelled rows."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port()}
    gives: ClassVar[dict[str, Kind]] = {EVALUATION: "evaluation"}

    type: Literal["evaluate"] = "evaluate"
    metrics: list[str] = Field(
        default=[],
        exclude_if=unset,
        description="Functions of the project that measure the model as well, such as steps.metrics:profit",
    )

    def code_hash(self, files: Mapping[str, str]) -> str:
        hashes = [code_hash(files, reference) for reference in self.metrics]
        return digest("".join(hashes)) if hashes else ""

    def judge(self, context: Context) -> Judge:
        return Judge.load(context.root, "", self.metrics)

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        model = trial.models.get("model")
        if model and model.target not in trial.frames[DATA].collect_schema():
            message = f"The input has no column {model.target}, which the model predicts"
            raise DefinitionError(message, field=f"inputs.{DATA}")
        self.judge(trial.context)
        return {EVALUATION: pl.LazyFrame(schema={"metric": pl.String, "value": pl.Float64})}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        model = execution.context.models["model"]
        frame = execution.frames[DATA].filter(pl.col(model.target).is_not_null()).collect()
        if frame.is_empty():
            raise StepError(f"No row has a value in {model.target}")
        answers = Answers.of(model, frame)
        metrics = self.judge(execution.context).measure(answers)
        execution.tracker.evaluation_log(model.manifest, self.outputs[EVALUATION], metrics, answers.rows)
        table = pl.LazyFrame({"metric": list(metrics), "value": list(metrics.values())})
        return {EVALUATION: Outcome(table, metrics=metrics, report=model_report(answers))}
