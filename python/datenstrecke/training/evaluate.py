"""Measures a model on labelled rows, and explains what it does there."""

import logging

import polars as pl

from datenstrecke.errand import Answer, Errand
from datenstrecke.errors import StepError
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.fairness import Fairness
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.profit import Profit
from datenstrecke.learning.report import Questions, model_report
from datenstrecke.spec import BaseSpec


class Evaluate(BaseSpec):
    metrics: list[str] = []
    """Functions of the project that measure the model as well."""
    threshold: float | None = None
    profit: Profit | None = None
    groups: list[str] = []
    fairness: Fairness | None = None
    explain: bool = True
    outputs: dict[str, str]

    def run(self, errand: Errand) -> Answer:
        model = errand.models["model"]
        frame = errand.frames["data"].filter(pl.col(model.target).is_not_null()).collect()
        if frame.is_empty():
            raise StepError(f"No row has a value in {model.target}")
        answers, judge = Answers.of(model, frame, self.threshold), Judge.load(errand.context.root, "", self.metrics)
        metrics = judge.measure(answers)
        if self.profit:
            if not answers.binary:
                raise StepError("A profit needs a model with two classes")
            metrics["profit"] = self.profit.average(answers)
        questions = Questions(self.threshold, self.profit, self.groups, self.fairness, self.explain)
        report = model_report(answers, frame, judge, metrics, questions)
        # A check can hold a model back that treats groups differently.
        for compared in report.fairness:
            if "demographic_parity" in compared.measures:
                metrics[f"parity_{compared.column}"] = compared.measures["demographic_parity"]
        for found in report.warnings:
            logging.getLogger("datenstrecke").warning(found.message)
        assert model.manifest
        errand.tracker.evaluation_log(model.manifest, self.outputs["evaluation"], metrics, answers.rows)
        return Answer({"metrics": metrics, "report": report.model_dump(mode="json")})
