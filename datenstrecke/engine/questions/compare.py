from dataclasses import replace
from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.curves import Curves, curves_classes, errors_spread
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.questions.opening import evaluated_rows
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.transforms.evaluate import EVALUATION, Evaluate
from datenstrecke.engine.workspace import Workspace

MOST = 50_000


class Version(BaseSpec):
    node: str
    fingerprint: str


class Compare(BaseQuestion):
    """How good are several models on the very same rows? The rows are the ones of an evaluation."""

    type: Literal["compare"] = "compare"
    versions: list[Version] = Field(min_length=2, max_length=4)

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        manifest = workspace.store.manifest_get(self.node, self.fingerprint)
        if manifest is None:
            raise StepError(f"This snapshot of {self.node} is not there any more")
        source, frame = evaluated_rows(workspace, manifest)
        models = [model_open(workspace, version.node, version.fingerprint) for version in self.versions]
        for version, model in zip(self.versions, models, strict=True):
            self.fits(version, model, models[0], frame)
        models = self.aligned(models)
        # A series with holes would be another one.
        rows = frame if models[0].timeline else sample_take(frame.drop_nulls(models[0].target), MOST)
        evaluate = self.evaluate(workspace, manifest)
        judge, answers = (
            evaluate.judge(workspace.context),
            [self.said(evaluate, model, rows, workspace) for model in models],
        )
        found = []
        for version, answer, curves in zip(self.versions, answers, self.curves(answers), strict=True):
            metrics = evaluate.measure(answer, judge) if answer.binary else judge.measure(answer)
            found.append(
                {
                    **version.model_dump(),
                    "metrics": {name: rounded(value) for name, value in metrics.items()},
                    "minimized": [name for name in metrics if name in judge.minimized],
                    "curves": curves,
                }
            )
        return {"source": source, "rows": answers[0].rows.height, "models": found}

    def aligned(self, models: list[Model]) -> list[Model]:
        """Models that forecast are asked from the same times on, which are the ones that none of them has seen."""
        timelines = [model.timeline for model in models if model.timeline]
        if not timelines:
            return models
        if len({(timeline.horizon, timeline.gap, timeline.every) for timeline in timelines}) > 1:
            said = " and ".join(timeline.pace.said(timeline.horizon) for timeline in timelines)
            raise StepError(f"These models look {said} ahead, so no forecast of one belongs to one of the other")
        until = max(timeline.until for timeline in timelines if timeline.until)
        return [
            replace(model, timeline=line.model_copy(update={"until": until}))
            for model, line in zip(models, timelines, strict=True)
        ]

    def fits(self, version: Version, model: Model, first: Model, frame: pl.DataFrame) -> None:
        """Whether a model can be measured on the rows, and compared with the first one."""
        if (model.target, model.task) != (first.target, first.task):
            said = [model.target or "no column", first.target or "no column"]
            raise StepError(f"{version.node} predicts {said[0]}, and {self.versions[0].node} {said[1]}")
        missing = [name for name in [model.target, *model.features] if name not in frame.columns]
        if missing:
            raise StepError(f"{version.node} cannot be measured on these rows, which lack {', '.join(missing)}")

    def evaluate(self, workspace: Workspace, manifest: Manifest) -> Evaluate:
        """The transform behind the evaluation, for its threshold, its profit and the metrics of the project."""
        found = workspace.project.transforms.get(manifest.transform)
        if isinstance(found, Evaluate):
            return found.model_copy(update={"recorded": False})
        return Evaluate(outputs={EVALUATION: self.node})

    def said(self, evaluate: Evaluate, model: Model, rows: pl.DataFrame, workspace: Workspace) -> Answers:
        # A threshold is for two classes only.
        asked = evaluate if len(model.classes) == 2 else evaluate.model_copy(update={"threshold": None})
        return asked.answers(model, rows, workspace.context)

    def curves(self, answers: list[Answers]) -> list[dict[str, Curves]]:
        """The curves of each model by class. A regression has one class without a name."""
        if answers[0].model.task in ("regression", "forecasting"):
            return [{"": {"residual_density": points}} for points in errors_spread(answers)]
        found = [curves_classes(answer) for answer in answers]
        # Of two classes, the curves of the second one say it all.
        return [
            {str(answer.model.classes[1]): curves.get(str(answer.model.classes[1]), {})} if answer.binary else curves
            for answer, curves in zip(answers, found, strict=True)
        ]
