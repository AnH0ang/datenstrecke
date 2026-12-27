from collections.abc import Mapping
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.model import Model, ModelSpec
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.steps.context import RunContext
from datenstrecke.engine.steps.function import StepFunction
from datenstrecke.engine.steps.loading import step_load, step_of
from datenstrecke.engine.transforms.base import BaseLazyTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import Port, Signature


class Python(BaseLazyTransform):
    """Runs a Python function of the project. Its arguments are the input ports, its results the output ports."""

    takes: ClassVar[dict[str, Port]] = {}

    type: Literal["python"] = "python"
    function: str = Field(pattern=r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$", description="Such as steps.features:bin_recency")
    params: dict[str, Any] = Field(default={}, description="Keyword arguments of the function")

    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        step = functions.get(self.function)
        if step is None:
            return Signature({}, None, Port(None, required=False))
        inputs = {name: Port("model" if hint == "model" else "table") for name, hint in step.inputs.items()}
        return Signature(inputs, step.ports)

    def code(self, files: Mapping[str, str]) -> str:
        return code_hash(files, self.function)

    def compile(self, inputs: Frames, context: Context) -> Frames:
        results = self.call(inputs, context)
        if any(isinstance(result, Model) for result in results.values()):
            raise StepError(f"{self.function} returns a model and cannot be read as a table")
        return {port: result.lazy() for port, result in results.items()}

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        lazy = step_of(step_load(trial.context.root, self.function), self.function).lazy
        return super().check(trial) if lazy else {}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        return {
            port: self.model_log(result, port, execution) if isinstance(result, Model) else Outcome(result.lazy())
            for port, result in self.call(execution.frames, execution.context).items()
        }

    def model_log(self, model: Model, port: str, execution: Execution) -> Outcome:
        """A model that a function returns is logged, versioned and gated like one of a train transform."""
        frame = next(iter(execution.frames.values())).select(*model.features, model.target).collect()
        model.schema = model.schema or {name: str(frame.schema[name]) for name in model.features}
        manifest = execution.tracker.model_log(name=self.outputs[port], model=model, frame=frame, tags=execution.tags)
        return Outcome(model=manifest, metrics=model.metrics)

    def call(self, inputs: Frames, context: Context) -> dict[str, Any]:
        """The results of the function, by output port."""
        function = step_load(context.root, self.function)
        step = step_of(function, self.function)
        params = {param.name: param.required for param in step.params}
        for name in self.params:
            if name not in params:
                raise DefinitionError(f"{self.function} has no argument {name}", field=f"params.{name}")
        for name, required in params.items():
            if required and name not in self.params:
                raise DefinitionError(f"{self.function} needs the parameter {name}", field=f"params.{name}")
        if set(step.inputs) != set(self.inputs):
            raise DefinitionError(f"{self.function} takes the inputs {', '.join(step.inputs)}", field="inputs")
        arguments: dict[str, Any] = {}
        for name, hint in step.inputs.items():
            value = context.models[name] if hint == "model" else inputs[name]
            arguments[name] = value.collect() if hint == "eager" else value
        if step.context:
            arguments[step.context] = RunContext.of(context)
        result = function(**arguments, **context.resolve(self.params))
        results = result if isinstance(result, dict) else {next(iter(step.outputs)): result}
        if set(results) != set(self.outputs):
            raise DefinitionError(f"{self.function} gives the outputs {', '.join(results)}", field="outputs")
        return results
