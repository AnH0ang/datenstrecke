from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.nodes.base import Kind, LazyNode, Name, Reference


class Predict(LazyNode):
    """Scores rows with a model. Keeps the input columns and adds the prediction."""

    type: Literal["predict"] = "predict"
    model: Reference = Field(description="The model to use")
    input: Reference = Field(description="The rows to score")

    def references(self) -> dict[str, str]:
        return {"model": self.model, "self": self.input}

    def expects(self, local: Name) -> Kind:
        return "model" if local == "model" else "dataset"

    def compile(self, inputs: Frames, context: Context) -> Frames:
        model, frame = context.models["model"], inputs["self"]
        schema = pl.Schema({**frame.collect_schema(), **model.added()})
        # A filter on `prediction` must not move below the model, which would not find the column.
        scored = frame.map_batches(
            model.predict, schema=schema, predicate_pushdown=False, projection_pushdown=False, slice_pushdown=True
        )
        return {"": scored}
