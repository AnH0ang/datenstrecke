from typing import ClassVar, Literal

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, message_of
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.transforms.base import BaseLazyTransform, Trial
from datenstrecke.engine.transforms.ports import DATA, Port


class Query(BaseLazyTransform):
    """Transforms a table with an ordered list of ops. Joins read the other inputs by their port."""

    more: ClassVar[Port | None] = Port(required=False)

    type: Literal["query"] = "query"
    ops: list[BaseOp] = Field(description="The steps, applied in order to the input `data`")

    def mentions(self) -> list[tuple[str, str]]:
        return [(f"ops.{index}.{op.tag()}.with", port) for index, op in enumerate(self.ops) for port in op.ports()]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame = inputs[DATA]
        for op in self.ops:
            frame = op.apply(frame, inputs, context)
        return {DATA: frame}

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        frame = trial.frames[DATA]
        trial.stages.append(frame.collect_schema())
        for index, op in enumerate(self.ops):
            try:
                after = op.apply(frame, trial.frames, trial.context).collect().lazy()
            except (PolarsError, DefinitionError) as error:
                place = self.place_of(op, frame, trial.context)
                raise DefinitionError(message_of(error), field=f"ops.{index}.{op.tag()}{place}") from error
            frame = after
            trial.stages.append(frame.collect_schema())
        return {DATA: frame}

    def place_of(self, op: BaseOp, frame: pl.LazyFrame, context: Context) -> str:
        """The one expression of an op that fails, so that the error lands on its line."""
        for place, sql in op.expressions().items():
            try:
                frame.sql(f"SELECT {context.render(sql)} AS x FROM self").collect()
            except (PolarsError, DefinitionError):
                return f".{place}"
        return ""

    def body(self, context: Context) -> list[str]:
        return [f"    lf = {DATA}", *(f"    lf = lf.{op.export(context)}" for op in self.ops), "    return lf"]
