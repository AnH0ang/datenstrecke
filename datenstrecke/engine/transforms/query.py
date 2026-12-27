from collections.abc import Iterator, Mapping
from typing import ClassVar, Literal

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, message_of
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.steps.function import StepFunction
from datenstrecke.engine.transforms.base import BaseLazyTransform, Trial
from datenstrecke.engine.transforms.ports import DATA, Port, Signature


class Query(BaseLazyTransform):
    """Transforms a table with an ordered list of ops.

    Joins read the other inputs by their port, and an op can write the rows it leaves out to an output of its own.
    """

    more: ClassVar[Port | None] = Port(required=False)

    type: Literal["query"] = "query"
    ops: list[BaseOp] = Field(description="The steps, applied in order to the input `data`")

    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        return Signature(
            self.takes, dict.fromkeys([DATA, *(port for _, port in self.outputs_named())], "table"), self.more
        )

    def outputs_named(self) -> Iterator[tuple[str, str]]:
        """Field and output port, for every op that writes one of its own."""
        return ((f"ops.{index}.{op.tag()}", port) for index, op in enumerate(self.ops) for port in op.outputs())

    def problems(self) -> list[tuple[str, str]]:
        taken, found = {DATA}, []
        for place, port in self.outputs_named():
            if port in taken:
                found.append((place, f"The output {port} is already written. Choose another name"))
            taken.add(port)
        return found

    def mentions(self) -> list[tuple[str, str]]:
        return [(f"ops.{index}.{op.tag()}.with", port) for index, op in enumerate(self.ops) for port in op.ports()]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame, others = inputs[DATA], {}
        for op in self.ops:
            others |= op.others(Kit(frame, inputs, context))
            frame = op.apply(frame, inputs, context)
        return {DATA: frame, **others}

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        frame, others = trial.frames[DATA], {}
        trial.stages.append(frame.collect_schema())
        for index, op in enumerate(self.ops):
            try:
                others |= op.others(Kit(frame, trial.frames, trial.context))
                after = op.apply(frame, trial.frames, trial.context).collect().lazy()
            except (PolarsError, DefinitionError) as error:
                place = self.place_of(op, frame, trial.context)
                raise DefinitionError(message_of(error), field=f"ops.{index}.{op.tag()}{place}") from error
            if not op.settled():
                # Only the data tells the columns from here on.
                return others
            frame = after
            trial.stages.append(frame.collect_schema())
        return {DATA: frame, **others}

    def place_of(self, op: BaseOp, frame: pl.LazyFrame, context: Context) -> str:
        """The one expression of an op that fails, so that the error lands on its line."""
        for place, sql in op.expressions().items():
            try:
                frame.sql(f"SELECT {context.render(sql)} AS x FROM self").collect()
            except (PolarsError, DefinitionError):
                return f".{place}"
        return ""

    def body(self, context: Context) -> list[str]:
        kit, lines = Kit.written(self.inputs, context), [f"    lf = {DATA}"]
        for op in self.ops:
            lines += [f"    others[{port!r}] = {rows!r}" for port, rows in op.others(kit).items()]
            lines.append(f"    lf = lf.{op.export(context)}")
        if set(self.outputs) == {DATA}:
            return [*lines, "    return lf"]
        return ["    others = {}", *lines, f'    return {{"{DATA}": lf, **others}}']
