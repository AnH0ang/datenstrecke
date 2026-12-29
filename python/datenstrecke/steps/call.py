"""Runs the function of a python transform."""

from collections.abc import Callable
from typing import Any

import polars as pl
from polars.exceptions import PolarsError

from datenstrecke.errand import Answer, Errand
from datenstrecke.errors import DefinitionError, StepError, message_of
from datenstrecke.learning.inputs import sample_take
from datenstrecke.learning.model import Model
from datenstrecke.spec import BaseSpec
from datenstrecke.steps.context import RunContext
from datenstrecke.steps.function import StepFunction
from datenstrecke.steps.inline import inline_describe, inline_line, inline_load
from datenstrecke.steps.loading import step_load, step_of


class PythonStep(BaseSpec):
    code: str | None = None
    function: str | None = None
    params: dict[str, Any] = {}
    outputs: dict[str, str] = {}
    """Output port to the dataset that it writes."""

    @property
    def shown(self) -> str:
        """What messages call the function."""
        return self.function or "The function"

    def load(self, errand: Errand) -> tuple[Callable, StepFunction]:
        root = errand.context.root
        if self.function:
            function = step_load(root, self.function)
            return function, step_of(function, self.function)
        step = inline_describe(self.code or "")
        if step is None:
            raise DefinitionError("The code has no function with type hints", field="code")
        return inline_load(root, self.code or "", step.function), step

    def call(self, errand: Errand, function: Callable, step: StepFunction) -> dict[str, Any]:
        """The results of the function, by output port."""
        step.params_check(self.params)
        if set(step.inputs) != {*errand.frames, *errand.models}:
            raise DefinitionError(f"{self.shown} takes the inputs {', '.join(step.inputs)}", field="inputs")
        arguments: dict[str, Any] = {}
        for name, hint in step.inputs.items():
            if hint == "model":
                arguments[name] = errand.models[name]
            else:
                arguments[name] = errand.frames[name].collect() if hint == "eager" else errand.frames[name]
        if step.context:
            arguments[step.context] = RunContext.of(errand.context)
        result = function(**arguments, **self.params)
        results = result if isinstance(result, dict) else {next(iter(step.outputs)): result}
        if set(results) != set(self.outputs):
            raise DefinitionError(f"{self.shown} gives the outputs {', '.join(results)}", field="outputs")
        return results

    def run(self, errand: Errand) -> Answer:
        tables, models = {}, {}
        for port, result in self.call(errand, *self.load(errand)).items():
            if isinstance(result, Model):
                models[port], tables[port] = self.model_log(result, port, errand)
            else:
                tables[port] = result.lazy()
        return Answer(models, tables)

    def check(self, errand: Errand) -> Answer:
        """What the function makes of tables without rows, if it takes and gives nothing but plans."""
        try:
            function, step = self.load(errand)
            if not step.lazy:
                step.params_check(self.params)
                return Answer()
            return Answer(tables={port: result.lazy() for port, result in self.call(errand, function, step).items()})
        except (DefinitionError, StepError):
            raise
        except Exception as error:
            # Whatever the function raises on empty tables is an error of the definition, and never one of the check.
            line = inline_line(error)
            message = message_of(error) if isinstance(error, PolarsError) else f"{type(error).__name__}: {error}"
            at = f"code.{line}" if line else "code" if self.code else "function"
            raise DefinitionError(message, field=at) from error

    def model_log(self, model: Model, port: str, errand: Errand) -> tuple[dict[str, Any], pl.LazyFrame]:
        """A model that a function returns is logged, versioned and gated like one of a train transform."""
        frame = next(iter(errand.frames.values())).select(*model.features, model.target).collect()
        model.schema = model.schema or {name: str(frame.schema[name]) for name in model.features}
        manifest = errand.tracker.model_log(name=self.outputs[port], model=model, frame=frame, tags=errand.tags)
        return {"model": manifest.model_dump(mode="json"), "metrics": model.metrics}, sample_take(frame).lazy()
