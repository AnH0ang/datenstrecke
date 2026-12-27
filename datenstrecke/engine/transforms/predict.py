from typing import ClassVar, Literal

import polars as pl

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.transforms.base import BaseLazyTransform, Trial
from datenstrecke.engine.transforms.ports import DATA, Port


class Predict(BaseLazyTransform):
    """Scores rows with a model. Keeps the input columns and adds the prediction."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port()}

    type: Literal["predict"] = "predict"

    def compile(self, inputs: Frames, context: Context) -> Frames:
        model, frame = context.models["model"], inputs[DATA]
        schema = pl.Schema({**frame.collect_schema(), **model.added()})
        # A filter on `prediction` must not move below the model, which would not find the column.
        scored = frame.map_batches(
            model.predict, schema=schema, predicate_pushdown=False, projection_pushdown=False, slice_pushdown=True
        )
        return {DATA: scored}

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        model, frame = trial.models.get("model"), trial.frames[DATA]
        if model is None:
            return {}
        missing = [name for name in model.features if name not in frame.collect_schema()]
        if missing:
            raise DefinitionError(f"The model needs the columns {', '.join(missing)}", field=f"inputs.{DATA}")
        added = [pl.lit(None, dtype=type_parse(text)).alias(name) for name, text in model.added.items()]
        return {DATA: frame.with_columns(added)} if added else {}
