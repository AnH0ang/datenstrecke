from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning import Model
from datenstrecke.engine.nodes.base import Kind, LazyNode, Name, Reference
from datenstrecke.engine.steps import RunContext, signature_read, step_load


class Python(LazyNode):
    """Runs a Python function of the project."""

    type: Literal["python"] = "python"
    function: str = Field(pattern=r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$", description="Such as steps.features:bin_recency")
    inputs: dict[Name, Reference] = Field(default={}, description="Argument name to node")
    params: dict[str, Any] = Field(default={}, description="Keyword arguments of the function")

    def references(self) -> dict[str, str]:
        return dict(self.inputs)

    def expects(self, local: str) -> Kind | None:
        return None

    def outputs(self) -> list[str] | None:
        return None

    def compile(self, inputs: Frames, context: Context) -> Frames:
        frames: Frames = {}
        for name, result in self.call(inputs, context).items():
            if isinstance(result, Model):
                raise StepError(f"{self.function} returns a model and cannot be read as a dataset")
            frames[name] = result.lazy()
        return frames

    def call(self, inputs: Frames, context: Context) -> dict[str, pl.LazyFrame | pl.DataFrame | Model]:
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
        for name in [*(set(self.inputs) - set(signature.inputs)), *(set(self.params) - known)]:
            raise DefinitionError(f"{self.function} has no argument {name}", field="params")
        for param in signature.params:
            if param.required and param.name not in self.params:
                raise DefinitionError(f"{self.function} needs the parameter {param.name}", field=f"params.{param.name}")
        if signature.context:
            arguments[signature.context] = RunContext.of(context)
        result = function(**arguments, **context.resolve(self.params))
        return dict(result) if signature.outputs else {"": result}
