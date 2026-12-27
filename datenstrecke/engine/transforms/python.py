from collections.abc import Mapping
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning import Model
from datenstrecke.engine.steps import RunContext, StepDescription, signature_read, step_load
from datenstrecke.engine.transforms.base import DATA, LazyTransform, Port, Signature


class Python(LazyTransform):
    """Runs a Python function of the project. Its arguments are the input ports, its results the output ports."""

    takes: ClassVar[dict[str, Port]] = {}

    type: Literal["python"] = "python"
    function: str = Field(pattern=r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$", description="Such as steps.features:bin_recency")
    params: dict[str, Any] = Field(default={}, description="Keyword arguments of the function")

    def signature(self, steps: Mapping[str, StepDescription]) -> Signature:
        described = steps.get(self.function)
        if described is None:
            return Signature({}, None, Port(None, required=False))
        inputs = {name: Port("model" if kind == "model" else "dataset") for name, kind in described.inputs.items()}
        return Signature(inputs, described.ports())

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frames: Frames = {}
        for name, result in self.call(inputs, context).items():
            if isinstance(result, Model):
                raise StepError(f"{self.function} returns a model and cannot be read as a dataset")
            frames[name] = result.lazy()
        return frames

    def call(self, inputs: Frames, context: Context) -> dict[str, pl.LazyFrame | pl.DataFrame | Model]:
        """The results of the function, by output port. One result without a name takes the port of its kind."""
        function = step_load(context.root, self.function)
        signature = signature_read(function)
        arguments: dict[str, Any] = {}
        for name, kind in signature.inputs.items():
            if name not in self.inputs:
                raise DefinitionError(f"{self.function} needs the input {name}", field="inputs")
            if kind == "model":
                arguments[name] = context.models[name]
            elif kind == "eager":
                arguments[name] = inputs[name].collect()
            else:
                arguments[name] = inputs[name]
        known = {param.name for param in signature.params}
        for name in set(self.inputs) - set(signature.inputs):
            raise DefinitionError(f"{self.function} has no argument {name}", field=f"inputs.{name}")
        for name in set(self.params) - known:
            raise DefinitionError(f"{self.function} has no argument {name}", field=f"params.{name}")
        for param in signature.params:
            if param.required and param.name not in self.params:
                raise DefinitionError(f"{self.function} needs the parameter {param.name}", field=f"params.{param.name}")
        if signature.context:
            arguments[signature.context] = RunContext.of(context)
        result = function(**arguments, **context.resolve(self.params))
        results = dict(result) if signature.outputs else {"model" if isinstance(result, Model) else DATA: result}
        for port in results:
            if port not in self.outputs:
                raise DefinitionError(f"{self.function} returns {port}, which is not in outputs", field="outputs")
        for port in self.outputs:
            if port not in results:
                raise DefinitionError(f"{self.function} returns no {port}", field=f"outputs.{port}")
        return results
