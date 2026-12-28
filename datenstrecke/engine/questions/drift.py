from contextlib import suppress
from typing import Any, Literal

import polars as pl

from datenstrecke.engine.checks.drift import Drift, DriftBound
from datenstrecke.engine.drift import ColumnDrift
from datenstrecke.engine.drift.distribution import distribution
from datenstrecke.engine.drift.values import columns_shared
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.questions.opening import evaluated_rows
from datenstrecke.engine.statistics import EXACT
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.verify import training_absent
from datenstrecke.engine.workspace import Workspace

MOST = 20_000
"""More rows make the predictions for the reference slower and not better."""


class ShowDrift(BaseQuestion):
    """How do the rows of a dataset differ from the ones that a model learned from, and what does it say about them?"""

    type: Literal["drift"] = "drift"
    model: str
    evaluation: tuple[str, str] | None = None
    """An evaluation of the same version. What the model said about rows that it had not learned from is the better
    measure for what it says now."""

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        store = workspace.store
        manifest = store.manifest_get(self.node, self.fingerprint)
        if manifest is None or manifest.output is None:
            raise StepError(f"This build of {self.node} is not there any more")
        # The version that wrote the rows. A dataset that no model wrote is compared for the current one.
        version = manifest.parts.inputs.get(self.model) or workspace.current.get(self.model, "")
        model = store.manifest_get(self.model, version)
        if model is None or model.model is None:
            raise StepError(f"This version of {self.model} is not there any more")
        if absent := training_absent(workspace, model):
            raise StepError(absent)
        trained = store.manifest_get(*model.model.trained_on.split("@"))
        assert trained
        assert trained.output
        reference, frame = self.scan(workspace, trained), self.scan(workspace, manifest)
        bound, checked = self.bound(workspace)
        known = set(reference.collect_schema()) & set(frame.collect_schema())
        judged = bound.columns or [*columns_shared(reference, frame), *bound.bounds] if checked else []
        features = [name for name in model.model.features if name in known]
        columns = [name for name in dict.fromkeys([*features, *judged]) if name in known]
        opened = model_open(workspace, self.model, version)
        source, beside = self.said(workspace, opened, reference)
        # A threshold and the rules of a predict transform move the prediction, but not the probabilities behind it.
        # Of a model without a target, the score of an anomaly says more, and otherwise the cluster.
        wanted = "probability" if opened.target else "score"
        likely = [name for name in opened.added() if name.startswith(wanted)]
        outputs = [name for name in likely or ["prediction"] if name in frame.collect_schema()]
        weights = self.weights(workspace, model)
        return {
            "version": model.model.version,
            "trained_on": model.model.trained_on,
            "rows": {"before": trained.output.rows, "after": manifest.output.rows},
            "checked": checked,
            "columns": [
                {
                    "feature": name in features,
                    "judged": name in judged,
                    "importance": weights.get(name),
                    **self.shown(bound, reference, frame, name),
                }
                for name in columns
            ],
            "predictions": {
                "source": source or trained.node,
                "learned": not source,
                "rows": beside.height,
                "columns": [self.shown(DriftBound(against=self.model), beside.lazy(), frame, name) for name in outputs],
            },
        }

    def scan(self, workspace: Workspace, manifest: Manifest) -> pl.LazyFrame:
        """Up to a million rows, which is enough for a picture."""
        assert manifest.output
        return workspace.store.scan(manifest).gather_every(max(manifest.output.rows // EXACT, 1))

    def bound(self, workspace: Workspace) -> tuple[DriftBound, bool]:
        """What the check of the dataset says about this model, or the usual bounds where there is none."""
        dataset = workspace.project.datasets.get(self.node)
        for check in dataset.checks if dataset else []:
            if isinstance(check, Drift) and check.drift.against == self.model:
                return check.drift, True
        return DriftBound(against=self.model, warn=0.1), False

    def said(self, workspace: Workspace, model: Model, reference: pl.LazyFrame) -> tuple[str, pl.DataFrame]:
        """What the version says about rows that it had not learned from, and the name of their dataset.

        Once those are gone, about the rows that it did learn from.
        """
        found = workspace.store.manifest_get(*self.evaluation) if self.evaluation else None
        if found:
            with suppress(StepError):
                source, frame = evaluated_rows(workspace, found)
                return source, model.predict(sample_take(frame, MOST))
        return "", model.predict(sample_take(reference.collect(), MOST))

    def weights(self, workspace: Workspace, model: Manifest) -> dict[str, float]:
        """How much each feature matters, as a share: by what the model loses without it, or as its estimator says."""
        found = workspace.store.manifest_get(*self.evaluation) if self.evaluation else None
        losses = found.report.losses if found and found.report else []
        weights = {item.feature: max(item.loss, 0.0) for item in losses}
        if not any(weights.values()) and model.model and model.report:
            # The estimator weighs prepared columns: plan_pro belongs to the feature plan.
            longest = sorted(model.model.features, key=len, reverse=True)
            for name, weight in model.report.importance:
                own = next((feature for feature in longest if name == feature or name.startswith(f"{feature}_")), "")
                weights[own] = weights.get(own, 0) + weight
        total = sum(weights.values())
        return {name: rounded(weight / total) for name, weight in weights.items()} if total else {}

    def shown(self, bound: DriftBound, reference: pl.LazyFrame, frame: pl.LazyFrame, name: str) -> dict[str, Any]:
        measured: ColumnDrift = bound.compare(reference, frame, name)
        return {
            **measured.model_dump(),
            "value": rounded(measured.value),
            "status": measured.status,
            **distribution(reference, frame, name).model_dump(),
        }
