from collections.abc import Callable, Mapping
from typing import Annotated, Any, ClassVar, Literal, Self, override

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field, StringConstraints, model_validator

from datenstrecke.engine.errors import DefinitionError, StepError, message_of
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.model import Model, ModelSpec
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.steps.context import RunContext
from datenstrecke.engine.steps.function import StepFunction
from datenstrecke.engine.steps.inline import INLINE, inline_describe, inline_line, inline_load
from datenstrecke.engine.steps.loading import step_load, step_of
from datenstrecke.engine.transforms.base import BaseLazyTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.ports import Port, Signature

Reference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$")]


class Python(BaseLazyTransform):
    """Runs a Python function: its own, or one of the project.

    The arguments of the function are the input ports, and its results the output ports.
    """

    takes: ClassVar[dict[str, Port]] = {}
    blamed: ClassVar[str] = "code"

    type: Literal["python"] = "python"
    code: str | None = Field(default=None, description="Python code. Its last function with type hints is what runs")
    function: Reference | None = Field(
        default=None, description="In the place of code: a function of the project, such as steps.features:bin_recency"
    )
    params: dict[str, Any] = Field(default={}, description="Keyword arguments of the function")

    @model_validator(mode="after")
    def one_function(self) -> Self:
        if (self.code is None) == (self.function is None):
            raise ValueError("Give one of code or function")
        return self

    @property
    def shown(self) -> str:
        """What messages call the function."""
        return self.function or "The function"

    @override
    def definition(self) -> dict[str, Any]:
        # The code counts through its hash, so that a comment rebuilds nothing.
        return {name: value for name, value in super().definition().items() if name != "code"}

    @override
    def scripts(self) -> list[str]:
        return [self.code] if self.code else []

    @override
    def code_hash(self, files: Mapping[str, str]) -> str:
        if self.function:
            return code_hash(files, self.function)
        return code_hash({**files, f"{INLINE}.py": self.code or ""}, INLINE)

    @override
    def problems(self) -> list[tuple[str, str]]:
        if self.code is None:
            return []
        try:
            # This runs nothing, so it is safe where the code of a project never runs.
            compile(self.code, INLINE, "exec")
        except SyntaxError as error:
            return [(f"code.{error.lineno or 1}", error.msg)]
        if inline_describe(self.code) is None:
            hints = "pl.LazyFrame, pl.DataFrame or Model"
            return [("code", f"Write a function with type hints for its inputs and its result: {hints}")]
        return []

    @override
    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        step = functions.get(self.function) if self.function else inline_describe(self.code or "")
        if step is None or step.trains or step.measures:
            return Signature({}, None, Port(None, required=False))
        inputs = {name: Port("model" if hint == "model" else "table") for name, hint in step.inputs.items()}
        return Signature(inputs, step.ports)

    def compile(self, inputs: Frames, context: Context) -> Frames:
        results = self.call(inputs, context)
        if any(isinstance(result, Model) for result in results.values()):
            raise StepError(f"{self.shown} returns a model and cannot be read as a table")
        return {port: result.lazy() for port, result in results.items()}

    @override
    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        try:
            _, step = self.load(trial.context)
            return super().check(trial) if step.lazy else {}
        except (DefinitionError, StepError):
            raise
        except Exception as error:
            # Whatever the function raises on empty tables is an error of the definition, and never one of the check.
            line = inline_line(error)
            message = message_of(error) if isinstance(error, PolarsError) else f"{type(error).__name__}: {error}"
            at = f"code.{line}" if line else "code" if self.code else "function"
            raise DefinitionError(message, field=at) from error

    @override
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
        return Outcome(model=manifest, metrics=model.metrics, sample=sample_take(frame))

    def load(self, context: Context) -> tuple[Callable[..., Any], StepFunction]:
        """The function and its description."""
        if self.function:
            function = step_load(context.root, self.function)
            return function, step_of(function, self.function)
        step = inline_describe(self.code or "")
        if step is None:
            raise DefinitionError("The code has no function with type hints", field="code")
        return inline_load(context.root, self.code or "", step.function), step

    def call(self, inputs: Frames, context: Context) -> dict[str, Any]:
        """The results of the function, by output port."""
        function, step = self.load(context)
        step.params_check(self.params)
        if set(step.inputs) != set(self.inputs):
            raise DefinitionError(f"{self.shown} takes the inputs {', '.join(step.inputs)}", field="inputs")
        arguments: dict[str, Any] = {}
        for name, hint in step.inputs.items():
            value = context.models[name] if hint == "model" else inputs[name]
            arguments[name] = value.collect() if hint == "eager" else value
        if step.context:
            arguments[step.context] = RunContext.of(context)
        result = function(**arguments, **context.resolve(self.params))
        results = result if isinstance(result, dict) else {next(iter(step.outputs)): result}
        if set(results) != set(self.outputs):
            raise DefinitionError(f"{self.shown} gives the outputs {', '.join(results)}", field="outputs")
        return results
