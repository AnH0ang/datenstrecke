from typing import ClassVar, Literal

import polars as pl

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.transforms.base import DATA, LazyTransform, Port


class Predict(LazyTransform):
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
