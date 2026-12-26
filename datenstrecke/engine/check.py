"""The static check: every schema and every expression, before any row is read."""

import difflib
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.engine.checks.metric import Metric
from datenstrecke.engine.errors import DefinitionError, StepError, column_missing
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.learning import estimator_class, features_choose
from datenstrecke.engine.nodes import Node
from datenstrecke.engine.nodes.evaluate import Evaluate
from datenstrecke.engine.nodes.predict import Predict
from datenstrecke.engine.nodes.python import Python
from datenstrecke.engine.nodes.query import Query
from datenstrecke.engine.nodes.sink import Sink
from datenstrecke.engine.nodes.source import Source
from datenstrecke.engine.nodes.split import Split
from datenstrecke.engine.nodes.sql import Sql
from datenstrecke.engine.nodes.train import Train
from datenstrecke.engine.project import Diagnostic, Project
from datenstrecke.engine.steps import signature_read, step_load
from datenstrecke.engine.store import Store
from datenstrecke.engine.verify import aggregate

COLUMN = re.compile(r'unable to find column "([^"]+)"; valid columns: \[(.*?)\]')

type Schemas = dict[str, dict[str, str]]
"""Output name to columns with their types."""


class Checked(BaseModel):
    diagnostics: list[Diagnostic]
    schemas: dict[str, Schemas]
    """Nodes whose schema is known. A step that needs data shows up after its first build."""
    ops: dict[str, list[dict[str, str]]]
    """For a query node: the schema before the first op and after each op."""


def message_of(error: Exception) -> str:
    text = str(error).split("\n")[0]
    found = COLUMN.search(text)
    if found:
        return column_missing(found[1], re.findall(r'"([^"]+)"', found[2]))
    return text


def empty(schema: pl.Schema) -> pl.LazyFrame:
    return pl.LazyFrame(schema=schema)


def shown(schema: pl.Schema) -> dict[str, str]:
    return {name: str(dtype) for name, dtype in schema.items()}


@dataclass
class Checker:
    project: Project
    context: Context
    store: Store | None = None
    current: dict[str, str] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    known: dict[str, dict[str, pl.Schema]] = field(default_factory=dict)
    ops: dict[str, list[dict[str, str]]] = field(default_factory=dict)

    def run(self) -> Checked:
        broken = {item.node for item in self.project.diagnostics if item.severity == "error"}
        if not any(item.code == "cycle" for item in self.project.diagnostics):
            for name in self.project.order:
                if name not in broken:
                    self.node_check(name, self.project.nodes[name])
        return Checked(
            diagnostics=[*self.project.diagnostics, *self.diagnostics],
            schemas={
                name: {output: shown(schema) for output, schema in outputs.items()}
                for name, outputs in self.known.items()
            },
            ops=self.ops,
        )

    def add(self, name: str, error: Exception | str, field_name: str = "", **values: Any) -> None:
        message = error if isinstance(error, str) else message_of(error)
        if isinstance(error, DefinitionError):
            field_name = error.field or field_name
            values.setdefault("code", error.code)
        self.diagnostics.append(self.project.diagnostic(name, message, field_name, **values))

    def inputs(self, node: Node) -> Frames | None:
        """Empty frames with the right columns, or None while a schema upstream is unknown."""
        frames: Frames = {}
        for local, reference in node.references().items():
            upstream, _, output = reference.partition(".")
            if node.expects(local) == "model" or self.project.nodes[upstream].kind == "model":
                continue
            if output not in self.known.get(upstream, {}):
                return None
            frames[local] = empty(self.known[upstream][output])
        return frames

    def node_check(self, name: str, node: Node) -> None:
        before = len(self.diagnostics)
        frames = self.inputs(node)
        if frames is None:
            self.fall_back(name)
        else:
            handler = HANDLERS.get(type(node), Checker.other_check)
            try:
                handler(self, name, node, frames)
            except (PolarsError, DefinitionError, StepError, ValueError, ImportError, OSError) as error:
                self.add(name, error)
        if len(self.diagnostics) == before and name in self.known:
            self.checks_check(name, node)

    def fall_back(self, name: str) -> None:
        """A schema that only a build can tell is read from the last snapshot."""
        store = self.store
        manifest = store.manifest_get(name, self.current[name]) if store and name in self.current else None
        if store and manifest:
            self.known[name] = {output: store.scan(manifest, output).collect_schema() for output in manifest.outputs}

    def settle(self, name: str, outputs: Frames) -> None:
        """Resolve the plans, and run them on no rows, which finds type errors that the schema does not show."""
        self.known[name] = {output: frame.collect_schema() for output, frame in outputs.items()}
        for frame in outputs.values():
            frame.collect()

    def source_check(self, name: str, node: Source, frames: Frames) -> None:
        self.known[name] = {"": node.compile(frames, self.context)[""].collect_schema()}

    def query_check(self, name: str, node: Query, frames: Frames) -> None:
        frame = frames["self"]
        self.ops[name] = [shown(frame.collect_schema())]
        for index, op in enumerate(node.ops):
            try:
                frame = op.apply(frame, frames, self.context)
                schema = frame.collect_schema()
                frame.collect()
            except (PolarsError, DefinitionError) as error:
                inner = self.expression_at(frames, node, index)
                self.add(name, error, f"ops.{index}.{inner or op.tag()}")
                return
            self.ops[name].append(shown(schema))
            frame = empty(schema)
        self.known[name] = {"": frame.collect_schema()}

    def expression_at(self, frames: Frames, node: Query, index: int) -> str:
        """The one expression of an op that fails, so that the error lands on its line."""
        op = node.ops[index]
        named = {"with_columns": ("", lambda sql: sql), "group_by": ("agg", lambda sql: sql)}.get(op.tag())
        if not named:
            return ""
        frame = empty(self.schema_at(frames, node, index))
        inner = getattr(op, op.tag())
        entries = inner if op.tag() == "with_columns" else inner.agg
        for key, sql in entries.items():
            try:
                frame.sql(f"SELECT {self.context.render(sql)} AS x FROM self").collect()
            except (PolarsError, DefinitionError):
                return ".".join(part for part in (op.tag(), named[0], key) if part)
        return ""

    def schema_at(self, frames: Frames, node: Query, index: int) -> pl.Schema:
        frame = frames["self"]
        for op in node.ops[:index]:
            frame = op.apply(frame, frames, self.context)
        return frame.collect_schema()

    def sql_check(self, name: str, node: Sql, frames: Frames) -> None:
        try:
            self.settle(name, node.compile(frames, self.context))
        except (PolarsError, DefinitionError) as error:
            self.add(name, error, "query")

    def split_check(self, name: str, node: Split, frames: Frames) -> None:
        schema = frames["self"].collect_schema()
        missing = [key for key in node.by if key not in schema]
        if missing:
            self.add(name, column_missing(missing[0], schema.names()), "by")
            return
        self.known[name] = dict.fromkeys(node.into, schema)

    def python_check(self, name: str, node: Python, frames: Frames) -> None:
        signature = signature_read(step_load(self.context.root, node.function))
        for local, reference in node.inputs.items():
            wanted = signature.inputs.get(local)
            gives = self.project.nodes[reference.split(".")[0]].kind
            if wanted and (wanted == "model") != (gives == "model"):
                self.add(name, f"{local} takes a {'model' if wanted == 'model' else 'dataset'}", "inputs")
                return
        if signature.lazy:
            self.settle(name, node.compile(frames, self.context))
        else:
            self.fall_back(name)

    def train_check(self, name: str, node: Train, frames: Frames) -> None:
        features_choose(frames["self"].collect_schema(), node.target, node.features, node.exclude)
        found = estimator_class(node.estimator)
        known = found().get_params()  # type: ignore[attr-defined]
        flexible = node.estimator.startswith(("lightgbm.", "xgboost."))
        for key in node.params:
            if key not in known and not flexible:
                close = difflib.get_close_matches(key, known, n=1)
                hint = f". Did you mean {close[0]}?" if close else ""
                self.add(name, f"{found.__name__} has no parameter {key}{hint}", f"params.{key}")
        if node.validation.input:
            features_choose(frames["validation"].collect_schema(), node.target, node.features, node.exclude)

    def predict_check(self, name: str, node: Predict, frames: Frames) -> None:
        trainer, schema = self.project.nodes[node.model.split(".")[0]], frames["self"].collect_schema()
        manifest = self.model_manifest(node.model)
        if manifest:
            missing = [feature for feature in manifest.features if feature not in schema]
            if missing:
                self.add(name, f"The model needs the columns {', '.join(missing)}", "input")
                return
            from datenstrecke.engine.dtypes import type_parse

            added = {column: type_parse(text) for column, text in manifest.added.items()}
            self.known[name] = {"": pl.Schema({**schema, **added})}
        elif isinstance(trainer, Train) and isinstance(trainer.estimator, str):
            from sklearn.base import is_regressor

            target = self.known.get(trainer.input.split(".")[0], {}).get(trainer.input.partition(".")[2], {})
            if is_regressor(estimator_class(trainer.estimator)()):
                self.known[name] = {"": pl.Schema({**schema, "prediction": pl.Float64()})}
            elif target.get(trainer.target) == pl.Boolean:
                added = {"prediction": pl.Boolean(), "probability": pl.Float64()}
                self.known[name] = {"": pl.Schema({**schema, **added})}

    def model_manifest(self, reference: str) -> Any:
        name = reference.split(".")[0]
        manifest = self.store.manifest_get(name, self.current[name]) if self.store and name in self.current else None
        return manifest.model if manifest else None

    def evaluate_check(self, name: str, node: Evaluate, frames: Frames) -> None:
        trainer = self.project.nodes[node.model.split(".")[0]]
        columns = frames["self"].collect_schema().names()
        if isinstance(trainer, Train) and trainer.target not in columns:
            self.add(name, f"The input has no column {trainer.target}, which the model predicts", "input")
        self.known[name] = {"": pl.Schema({"metric": pl.String(), "value": pl.Float64()})}

    def sink_check(self, name: str, node: Sink, frames: Frames) -> None:
        if node.connection not in self.context.connections:
            message = f"{node.connection} has no binding in {self.context.environment}, so this sink cannot write here"
            self.add(name, message, "connection", severity="warning", code="no_binding")

    def other_check(self, name: str, node: Node, frames: Frames) -> None:
        self.fall_back(name)

    def checks_check(self, name: str, node: Node) -> None:
        schema = next(iter(self.known[name].values()))
        for index, check in enumerate(node.checks):
            if isinstance(check, Metric) and node.type not in ("train", "evaluate", "python"):
                self.add(name, "A metric check belongs to a train or an evaluate node", f"checks.{index}")
                continue
            try:
                aggregate(empty(schema), [(index, check)], self.context)
            except (PolarsError, DefinitionError) as error:
                self.add(name, error, f"checks.{index}.{check.tag()}")


HANDLERS: dict[type[Node], Callable[..., None]] = {
    Source: Checker.source_check,
    Query: Checker.query_check,
    Sql: Checker.sql_check,
    Split: Checker.split_check,
    Python: Checker.python_check,
    Train: Checker.train_check,
    Predict: Checker.predict_check,
    Evaluate: Checker.evaluate_check,
    Sink: Checker.sink_check,
}


def project_check(
    project: Project, context: Context, store: Store | None = None, current: dict[str, str] | None = None
) -> Checked:
    return Checker(project, replace(context, root=project.root), store, current or {}).run()
