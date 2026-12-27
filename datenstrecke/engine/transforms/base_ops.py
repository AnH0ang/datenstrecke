from abc import ABC, abstractmethod
from typing import override

import polars as pl
from polars.exceptions import PolarsError

from datenstrecke.engine.errors import DefinitionError, message_of
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.ops import BaseOp
from datenstrecke.engine.ops.kit import Kit
from datenstrecke.engine.transforms.base import BaseLazyTransform, Trial
from datenstrecke.engine.transforms.ports import DATA


class BaseOpsTransform(BaseLazyTransform, ABC):
    """A transform that applies ops to its input `data`, one after the other."""

    @abstractmethod
    def steps(self) -> dict[str, BaseOp]:
        """The ops, each by its place in the definition, where its errors are shown."""

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frame, others = inputs[DATA], {}
        for op in self.steps().values():
            others |= op.aside(Kit(frame, inputs, context))
            frame = op.apply(frame, inputs, context) if op.enabled else frame
        return {DATA: frame, **others}

    @override
    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        frame, others = trial.frames[DATA], {}
        trial.stages.append(frame.collect_schema())
        for place, op in self.steps().items():
            try:
                others |= op.aside(Kit(frame, trial.frames, trial.context))
                after = op.apply(frame, trial.frames, trial.context).collect().lazy() if op.enabled else frame
            except (PolarsError, DefinitionError) as error:
                inside = self.expression_broken(op, frame, trial.context)
                field = ".".join(filter(None, [place, inside]))
                raise DefinitionError(message_of(error), field=field) from error
            if op.enabled and not op.settled():
                # Only the data tells the columns from here on.
                return others
            frame = after
            trial.stages.append(frame.collect_schema())
        return {DATA: frame, **others}

    def expression_broken(self, op: BaseOp, frame: pl.LazyFrame, context: Context) -> str:
        """The place of the one expression that fails, so that the error lands on its line."""
        for place, sql in op.expressions().items():
            try:
                frame.sql(f"SELECT {context.render(sql)} AS x FROM self").collect()
            except (PolarsError, DefinitionError):
                return place
        return ""

    @override
    def body(self, context: Context) -> list[str]:
        kit, lines = Kit.written(self.inputs, context), [f"    lf = {DATA}"]
        for op in self.steps().values():
            lines += [f"    # {line}" for line in op.comment.splitlines() if op.enabled]
            lines += [f"    others[{port!r}] = {rows!r}" for port, rows in op.aside(kit).items()]
            if op.enabled:
                lines.append(f"    lf = lf.{op.export(context)}")
        if set(self.outputs) == {DATA}:
            return [*lines, "    return lf"]
        return ["    others = {}", *lines, f'    return {{"{DATA}": lf, **others}}']
