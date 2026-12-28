from typing import Annotated, ClassVar, Literal

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError, message_of
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.learning.model import ModelManifest, ModelSpec
from datenstrecke.engine.learning.reasons import REASONS, reasons_give
from datenstrecke.engine.learning.thresholds import Threshold, threshold_resolve
from datenstrecke.engine.transforms.base import BaseLazyTransform, Trial
from datenstrecke.engine.transforms.ports import DATA, Port


class Override(BaseSpec):
    """A rule of the business that counts more than the model."""

    when: str = Field(min_length=1, description="The rows it is for. It can use prediction and probability")
    prediction: bool | int | float | str = Field(description="What is said for these rows instead")
    name: str = Field(default="", description="What the column override says. Empty is the expression")


class Predict(BaseLazyTransform):
    """Scores rows with a model. Keeps the input columns and adds the prediction."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port()}

    type: Literal["predict"] = "predict"
    threshold: Threshold = Field(default=None, exclude_if=unset)
    reasons: Annotated[int, Field(ge=1, le=20)] | None = Field(
        default=None,
        exclude_if=unset,
        description="Adds the column reasons: this many features that moved the prediction the most",
    )
    overrides: list[Override] = Field(
        default=[],
        exclude_if=unset,
        description="Rules that replace a prediction. The first one that is true for a row counts",
    )

    def compile(self, inputs: Frames, context: Context) -> Frames:
        model, frame = context.models["model"], inputs[DATA]
        threshold = threshold_resolve(self.threshold, context)
        explained = {"reasons": REASONS} if self.reasons else {}
        schema = pl.Schema({**frame.collect_schema(), **model.added(), **explained})

        def score(rows: pl.DataFrame) -> pl.DataFrame:
            scored = model.predict(rows, threshold)
            return scored.with_columns(reasons_give(model, rows, self.reasons)) if self.reasons else scored

        # A filter on `prediction` must not move below the model, which would not find the column.
        scored = frame.map_batches(
            score, schema=schema, predicate_pushdown=False, projection_pushdown=False, slice_pushdown=True
        )
        return {DATA: self.override(scored, context)}

    def override(self, scored: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        """The rules after the model, with a column that says which one was used."""
        if not self.overrides:
            return scored
        cases = " ".join(f"WHEN ({context.render(rule.when)}) THEN {at}" for at, rule in enumerate(self.overrides))
        ruled = scored.sql(f"SELECT *, CASE {cases} END AS __rule FROM self")
        kind = scored.collect_schema()["prediction"]
        places, rule = list(range(len(self.overrides))), pl.col("__rule")
        said = pl.Series([item.prediction for item in self.overrides], strict=False).cast(kind)
        names = [item.name or item.when for item in self.overrides]
        return ruled.with_columns(
            pl.coalesce(rule.replace_strict(places, said, default=None), "prediction").alias("prediction"),
            rule.replace_strict(places, names, default=None, return_dtype=pl.String).alias("override"),
        ).drop("__rule")

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        model, frame = trial.models.get("model"), trial.frames[DATA]
        if model is None:
            return {}
        if model.timeline:
            message = "This model says how series go on, and nothing about single rows. Use a forecast transform"
            raise DefinitionError(message, field="inputs.model")
        missing = [name for name in model.features if name not in frame.collect_schema()]
        if missing:
            raise DefinitionError(f"The model needs the columns {', '.join(missing)}", field=f"inputs.{DATA}")
        threshold_resolve(self.threshold, trial.context)
        if not model.added:
            return {}
        # A clustering says with `probability` how sure it is of the cluster.
        if self.threshold is not None and not (model.target and "probability" in model.added):
            message = "A threshold needs a model with two classes that gives probabilities"
            raise DefinitionError(message, field="threshold")
        added = [pl.lit(None, dtype=type_parse(text)).alias(name) for name, text in model.added.items()]
        explained = [pl.lit(None, dtype=REASONS).alias("reasons")] if self.reasons else []
        scored = frame.with_columns(*added, *explained)
        for index, rule in enumerate(self.overrides):
            self.rule_check(rule, f"overrides.{index}", scored, model, trial.context)
        return {DATA: self.override(scored, trial.context)}

    def rule_check(self, rule: Override, at: str, scored: pl.LazyFrame, model: ModelSpec, context: Context) -> None:
        try:
            scored.sql(f"SELECT * FROM self WHERE {context.render(rule.when)}").collect()
        except (PolarsError, DefinitionError) as error:
            raise DefinitionError(message_of(error), field=f"{at}.when") from error
        classes = model.classes if isinstance(model, ModelManifest) else []
        if classes and rule.prediction not in classes:
            known = ", ".join(map(str, classes))
            raise DefinitionError(
                f"The model never predicts {rule.prediction}. Its classes: {known}", field=f"{at}.prediction"
            )
