"""The static check: every schema and every expression, before any row is read."""

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError, StepError, column_missing
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning import estimator_class, features_choose
from datenstrecke.engine.project import Diagnostic, Project
from datenstrecke.engine.steps import signature_read, step_load
from datenstrecke.engine.store import Store
from datenstrecke.engine.transforms import DATA, Transform
from datenstrecke.engine.transforms.evaluate import EVALUATION, Evaluate
from datenstrecke.engine.transforms.predict import Predict
from datenstrecke.engine.transforms.python import Python
from datenstrecke.engine.transforms.query import Query
from datenstrecke.engine.transforms.split import Split
from datenstrecke.engine.transforms.sql import Sql
from datenstrecke.engine.transforms.sync import Sync
from datenstrecke.engine.transforms.train import VALIDATION, Train
from datenstrecke.engine.verify import aggregate

COLUMN = re.compile(r'unable to find column "([^"]+)"; valid columns: \[(.*?)\]')
EVALUATED = pl.Schema({"metric": pl.String(), "value": pl.Float64()})

type Schema = dict[str, str]
"""Columns with their types."""


class Checked(BaseModel):
    diagnostics: list[Diagnostic]
    schemas: dict[str, Schema]
    """Data nodes whose schema is known. One that needs data shows up after its first build."""
    ops: dict[str, list[Schema]]
    """For a query transform: the schema before the first op and after each op."""


def message_of(error: Exception) -> str:
    text = str(error).split("\n")[0]
    found = COLUMN.search(text)
    if found:
        return column_missing(found[1], re.findall(r'"([^"]+)"', found[2]))
    return text


def empty(schema: pl.Schema) -> pl.LazyFrame:
    return pl.LazyFrame(schema=schema)


def shown(schema: pl.Schema) -> Schema:
    return {name: str(dtype) for name, dtype in schema.items()}


@dataclass
class Checker:
    project: Project
    context: Context
    store: Store | None = None
    current: dict[str, str] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    known: dict[str, pl.Schema] = field(default_factory=dict)
    ops: dict[str, list[Schema]] = field(default_factory=dict)

    def run(self) -> Checked:
        broken = {item.node for item in self.project.diagnostics if item.severity == "error"}
        if not any(item.code == "cycle" for item in self.project.diagnostics):
            for name in self.project.order:
                if name not in broken:
                    self.step_check(name)
        return Checked(
            diagnostics=[*self.project.diagnostics, *self.diagnostics],
            schemas={name: shown(schema) for name, schema in self.known.items()},
            ops=self.ops,
        )

    def add(self, name: str, error: Exception | str, field_name: str = "", **values: Any) -> None:
        message = error if isinstance(error, str) else message_of(error)
        if isinstance(error, DefinitionError):
            field_name = error.field or field_name
            values.setdefault("code", error.code)
        self.diagnostics.append(self.project.diagnostic(name, message, field_name, **values))

    def inputs(self, transform: Transform) -> Frames | None:
        """Empty frames with the right columns by port, or None while a schema upstream is unknown."""
        frames: Frames = {}
        for port, data in transform.inputs.items():
            if self.project.kinds.get(data) == "model":
                continue
            if data not in self.known:
                return None
            frames[port] = empty(self.known[data])
        return frames

    def step_check(self, name: str) -> None:
        before = len(self.diagnostics)
        transform = self.project.transforms.get(name)
        try:
            if transform is None:
                self.known[name] = self.project.data[name].scan(self.context).collect_schema()
            elif (frames := self.inputs(transform)) is None:
                self.fall_back(name)
            else:
                HANDLERS.get(type(transform), Checker.other_check)(self, name, transform, frames)
        except (PolarsError, DefinitionError, StepError, ValueError, ImportError, OSError) as error:
            self.add(name, error)
        if len(self.diagnostics) > before:
            return
        for data in self.project.outputs(name):
            self.place_check(data)
            if data in self.known:
                self.checks_check(data)

    def fall_back(self, name: str) -> None:
        """A schema that only a build can tell is read from the last snapshot."""
        store = self.store
        for data in self.project.outputs(name):
            manifest = store.manifest_get(data, self.current[data]) if store and data in self.current else None
            if store and manifest and manifest.output:
                self.known[data] = store.scan(manifest).collect_schema()

    def settle(self, transform: Transform, outputs: Frames) -> None:
        """Resolve the plans, and run them on no rows, which finds type errors that the schema does not show."""
        for port, frame in outputs.items():
            if port in transform.outputs:
                self.known[transform.outputs[port]] = frame.collect_schema()
        for frame in outputs.values():
            frame.collect()

    def query_check(self, name: str, transform: Query, frames: Frames) -> None:
        frame = frames[DATA]
        self.ops[name] = [shown(frame.collect_schema())]
        for index, op in enumerate(transform.ops):
            try:
                frame = op.apply(frame, frames, self.context)
                schema = frame.collect_schema()
                frame.collect()
            except (PolarsError, DefinitionError) as error:
                inner = self.expression_at(frames, transform, index)
                self.add(name, error, f"ops.{index}.{inner or op.tag()}")
                return
            self.ops[name].append(shown(schema))
            frame = empty(schema)
        self.known[transform.outputs[DATA]] = frame.collect_schema()

    def expression_at(self, frames: Frames, transform: Query, index: int) -> str:
        """The one expression of an op that fails, so that the error lands on its line."""
        op = transform.ops[index]
        named = {"with_columns": ("", lambda sql: sql), "group_by": ("agg", lambda sql: sql)}.get(op.tag())
        if not named:
            return ""
        frame = empty(self.schema_at(frames, transform, index))
        inner = getattr(op, op.tag())
        entries = inner if op.tag() == "with_columns" else inner.agg
        for key, sql in entries.items():
            try:
                frame.sql(f"SELECT {self.context.render(sql)} AS x FROM self").collect()
            except (PolarsError, DefinitionError):
                return ".".join(part for part in (op.tag(), named[0], key) if part)
        return ""

    def schema_at(self, frames: Frames, transform: Query, index: int) -> pl.Schema:
        frame = frames[DATA]
        for op in transform.ops[:index]:
            frame = op.apply(frame, frames, self.context)
        return frame.collect_schema()

    def sql_check(self, name: str, transform: Sql, frames: Frames) -> None:
        try:
            self.settle(transform, transform.compile(frames, self.context))
        except (PolarsError, DefinitionError) as error:
            self.add(name, error, "query")

    def split_check(self, name: str, transform: Split, frames: Frames) -> None:
        schema = frames[DATA].collect_schema()
        missing = [key for key in transform.by if key not in schema]
        if missing:
            self.add(name, column_missing(missing[0], schema.names()), "by")
            return
        for part in transform.into:
            self.known[transform.outputs[part]] = schema

    def sync_check(self, name: str, transform: Sync, frames: Frames) -> None:
        self.known[transform.outputs[DATA]] = frames[DATA].collect_schema()

    def python_check(self, name: str, transform: Python, frames: Frames) -> None:
        signature = signature_read(step_load(self.context.root, transform.function))
        for port, data in transform.inputs.items():
            wanted = signature.inputs.get(port)
            gives = self.project.kinds[data]
            if wanted and (wanted == "model") != (gives == "model"):
                self.add(name, f"{port} takes a {'model' if wanted == 'model' else 'dataset'}", f"inputs.{port}")
                return
        if signature.lazy:
            self.settle(transform, transform.compile(frames, self.context))
        else:
            self.fall_back(name)

    def train_check(self, name: str, transform: Train, frames: Frames) -> None:
        features_choose(frames[DATA].collect_schema(), transform.target, transform.features, transform.exclude)
        found = estimator_class(transform.estimator)
        known = found().get_params()  # type: ignore[attr-defined]
        flexible = transform.estimator.startswith(("lightgbm.", "xgboost."))
        for key in transform.params:
            if key not in known and not flexible:
                close = difflib.get_close_matches(key, known, n=1)
                hint = f". Did you mean {close[0]}?" if close else ""
                self.add(name, f"{found.__name__} has no parameter {key}{hint}", f"params.{key}")
        if VALIDATION in frames:
            schema = frames[VALIDATION].collect_schema()
            features_choose(schema, transform.target, transform.features, transform.exclude)

    def predict_check(self, name: str, transform: Predict, frames: Frames) -> None:
        model, schema = transform.inputs["model"], frames[DATA].collect_schema()
        manifest = self.model_manifest(model)
        trainer = self.project.transforms.get(self.project.step_of(model))
        if manifest:
            missing = [feature for feature in manifest.features if feature not in schema]
            if missing:
                self.add(name, f"The model needs the columns {', '.join(missing)}", f"inputs.{DATA}")
                return
            added = {column: type_parse(text) for column, text in manifest.added.items()}
            self.known[transform.outputs[DATA]] = pl.Schema({**schema, **added})
        elif isinstance(trainer, Train):
            from sklearn.base import is_regressor

            learned = self.known.get(trainer.inputs.get(DATA, ""), pl.Schema())
            if is_regressor(estimator_class(trainer.estimator)()):
                self.known[transform.outputs[DATA]] = pl.Schema({**schema, "prediction": pl.Float64()})
            elif learned.get(trainer.target) == pl.Boolean:
                added = {"prediction": pl.Boolean(), "probability": pl.Float64()}
                self.known[transform.outputs[DATA]] = pl.Schema({**schema, **added})

    def model_manifest(self, data: str) -> Any:
        store = self.store
        manifest = store.manifest_get(data, self.current[data]) if store and data in self.current else None
        return manifest.model if manifest else None

    def evaluate_check(self, name: str, transform: Evaluate, frames: Frames) -> None:
        trainer = self.project.transforms.get(self.project.step_of(transform.inputs["model"]))
        columns = frames[DATA].collect_schema().names()
        if isinstance(trainer, Train) and trainer.target not in columns:
            message = f"The input has no column {trainer.target}, which the model predicts"
            self.add(name, message, f"inputs.{DATA}")
        self.known[transform.outputs[EVALUATION]] = EVALUATED

    def other_check(self, name: str, transform: Transform, frames: Frames) -> None:
        self.fall_back(name)

    def place_check(self, data: str) -> None:
        """A data node that a transform writes outside the store needs a binding where it is built."""
        spec, environment = self.project.data[data], self.context.environment
        if spec.external and data in self.project.origins and spec.connection not in self.context.connections:
            message = f"{spec.connection} has no binding in {environment}, so {data} cannot be written here"
            self.add(data, message, "connection", severity="warning", code="no_binding")

    def checks_check(self, data: str) -> None:
        for index, check in enumerate(self.project.data[data].checks):
            try:
                aggregate(empty(self.known[data]), [(index, check)], self.context)
            except (PolarsError, DefinitionError) as error:
                self.add(data, error, f"checks.{index}.{check.tag()}")


HANDLERS: dict[type[Transform], Callable[..., None]] = {
    Query: Checker.query_check,
    Sql: Checker.sql_check,
    Split: Checker.split_check,
    Sync: Checker.sync_check,
    Python: Checker.python_check,
    Train: Checker.train_check,
    Predict: Checker.predict_check,
    Evaluate: Checker.evaluate_check,
}


def project_check(
    project: Project, context: Context, store: Store | None = None, current: dict[str, str] | None = None
) -> Checked:
    return Checker(project, replace(context, root=project.root), store, current or {}).run()
