import logging
from collections.abc import Mapping
from typing import ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError, StepError, column_missing
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import unset
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.fairness import Fairness
from datenstrecke.engine.learning.interval import ENDS
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.model import Model, ModelSpec
from datenstrecke.engine.learning.profit import Profit
from datenstrecke.engine.learning.report import Questions, model_report
from datenstrecke.engine.learning.thresholds import Threshold, threshold_resolve
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import DATA, Port

EVALUATION = "evaluation"
TARGETLESS = (
    "The model learned without a target, so there is no truth to measure it by. Its page in the Studio shows what it "
    "found, and a `metric` check on the model guards it"
)


class Evaluate(BaseTransform):
    """Measures a model on labelled rows, and explains what it does there."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port()}
    gives: ClassVar[dict[str, Kind]] = {EVALUATION: "evaluation"}

    type: Literal["evaluate"] = "evaluate"
    metrics: list[str] = Field(
        default=[],
        exclude_if=unset,
        description="Functions of the project that measure the model as well, such as steps.metrics:profit",
    )
    threshold: Threshold = None
    profit: Profit | None = Field(
        default=None, description="What right and wrong predictions are worth. Gives the metric profit, per row"
    )
    groups: list[str] = Field(default=[], description="Columns whose values get metrics of their own, such as country")
    fairness: Fairness | None = Field(default=None, description="Compares how groups of rows are treated")
    explain: bool = Field(
        default=True, description="Importance, effects and dependence. They take thousands of predictions"
    )
    recorded: bool = Field(
        default=False,
        exclude_if=lambda on: not on,
        description="Measures the predictions that stand in the rows already, and asks the model for none",
    )

    def code_hash(self, files: Mapping[str, str]) -> str:
        hashes = [code_hash(files, reference) for reference in self.metrics]
        return digest("".join(hashes)) if hashes else ""

    def judge(self, context: Context) -> Judge:
        return Judge.load(context.root, "", self.metrics)

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        model, schema = trial.models.get("model"), trial.frames[DATA].collect_schema()
        if model and not model.target:
            raise DefinitionError(TARGETLESS, field="inputs.model")
        if model and model.target not in schema:
            message = f"The input has no column {model.target}, which the model predicts"
            raise DefinitionError(message, field=f"inputs.{DATA}")
        named = {"groups": self.groups, "fairness.columns": self.fairness.columns if self.fairness else []}
        for place, names in named.items():
            for name in names:
                if name not in schema:
                    raise DefinitionError(column_missing(name, schema.names()), field=place)
        threshold_resolve(self.threshold, trial.context)
        self.judge(trial.context)
        if self.profit and any(reference.endswith(":profit") for reference in self.metrics):
            message = "The field `profit` gives a metric with the same name as this function. Rename the function"
            raise DefinitionError(message, field="metrics")
        if self.recorded and model:
            for name in model.added:
                # An earlier version need not have given a range.
                if name not in schema and name not in ENDS:
                    message = f"The input brings no predictions along. {column_missing(name, schema.names())}"
                    raise DefinitionError(message, field="recorded")
        for name in ("threshold", "profit"):
            if model and model.added and "probability" not in model.added and getattr(self, name) is not None:
                message = f"A {name} needs a model with two classes that gives probabilities"
                raise DefinitionError(message, field=name)
        return {EVALUATION: pl.LazyFrame(schema={"metric": pl.String, "value": pl.Float64})}

    def answers(self, model: Model, frame: pl.DataFrame, context: Context) -> Answers:
        """What the model says about labelled rows, or what was said about them before."""
        threshold = threshold_resolve(self.threshold, context)
        return (Answers.read if self.recorded else Answers.of)(model, frame, threshold)

    def measure(self, answers: Answers, judge: Judge) -> dict[str, float]:
        metrics = judge.measure(answers)
        if self.profit:
            if not answers.binary:
                raise StepError("A profit needs a model with two classes")
            metrics["profit"] = self.profit.average(answers)
        return metrics

    def run(self, execution: Execution) -> dict[str, Outcome]:
        model = execution.context.models["model"]
        if not model.target:
            raise StepError(TARGETLESS)
        frame = execution.frames[DATA].filter(pl.col(model.target).is_not_null()).collect()
        answers, judge = self.answers(model, frame, execution.context), self.judge(execution.context)
        if answers.rows.is_empty():
            raise StepError(f"No row has a value in {model.target}")
        metrics = self.measure(answers, judge)
        threshold = threshold_resolve(self.threshold, execution.context)
        questions = Questions(threshold, self.profit, self.groups, self.fairness, self.explain)
        report = model_report(answers, answers.rows if answers.recorded else frame, judge, metrics, questions)
        # A check can hold a model back that treats groups differently.
        for compared in report.fairness:
            if "demographic_parity" in compared.measures:
                metrics[f"parity_{compared.column}"] = compared.measures["demographic_parity"]
        for found in report.warnings:
            logging.getLogger("datenstrecke").warning(found.message)
        execution.tracker.evaluation_log(model.manifest, self.outputs[EVALUATION], metrics, answers.rows)
        table = pl.LazyFrame({"metric": list(metrics), "value": list(metrics.values())})
        return {EVALUATION: Outcome(table, metrics=metrics, report=report)}
