"""The static check: every schema and every expression, before any row is read."""

from dataclasses import dataclass, field

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.checks import Subject
from datenstrecke.core.diagnostic import Diagnostic
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.messages import column_missing, message_of
from datenstrecke.flows.plugins import BROKEN
from datenstrecke.learning.model import ModelSpec
from datenstrecke.reports.check import reports_check
from datenstrecke.runs.verify import aggregate
from datenstrecke.runs.watching import watches_check
from datenstrecke.runs.workspace import Workspace
from datenstrecke.transforms import BaseLazyTransform, BaseTransform, Trial

type Schema = dict[str, str]
"""Columns with their types."""


class Checked(BaseModel):
    diagnostics: list[Diagnostic]
    schemas: dict[str, Schema]
    """Datasets whose schema is known. One that needs data shows up after its first build."""
    ops: dict[str, list[Schema]]
    """For a query transform: the schema before the first op and after each op."""
    remembered: list[str] = []
    """Datasets whose schema is that of the last build, because only another build can tell."""


def shown(schema: pl.Schema) -> Schema:
    return {name: str(dtype) for name, dtype in schema.items()}


@dataclass
class Checker:
    workspace: Workspace
    diagnostics: list[Diagnostic] = field(default_factory=list)
    schemas: dict[str, pl.Schema] = field(default_factory=dict)
    models: dict[str, ModelSpec] = field(default_factory=dict)
    ops: dict[str, list[Schema]] = field(default_factory=dict)
    remembered: list[str] = field(default_factory=list)

    def run(self) -> Checked:
        project = self.workspace.project
        broken = {item.node for item in project.errors}
        cyclic = any(item.code == "cycle" for item in project.errors)
        for name in [] if cyclic else project.order:
            if name not in broken and self.step_check(name):
                for dataset in project.outputs(name):
                    self.dataset_check(dataset)
        for name, query in project.begun.items():
            if all(dataset in self.schemas for dataset in query.inputs.values()):
                try:
                    self.trial(name, query)
                except (PolarsError, DefinitionError, StepError) as error:
                    self.report(name, error, "")
        return Checked(
            diagnostics=[
                *(Diagnostic(severity="warning", message=text, code="broken_package") for text in BROKEN),
                *project.diagnostics,
                *self.diagnostics,
                *watches_check(self.workspace),
                *reports_check(self.workspace, self.schemas),
            ],
            schemas={name: shown(schema) for name, schema in self.schemas.items()},
            ops=self.ops,
            remembered=self.remembered,
        )

    def report(self, name: str, error: Exception, at: str) -> None:
        code = "invalid"
        if isinstance(error, DefinitionError):
            at, code = error.field or at, error.code
        self.diagnostics.append(self.workspace.project.diagnostic(name, message_of(error), at, code=code))

    def step_check(self, name: str) -> bool:
        """Derive what the step will write. False says that the step has an error."""
        project = self.workspace.project
        transform = project.transforms.get(name)
        try:
            if transform is None:
                workspace, known = self.workspace, self.workspace.snapshot_asked(name)
                frame = workspace.store.scan(known) if known else project.datasets[name].head(workspace.context, 1)
                self.schemas[name] = frame.collect_schema()
            else:
                self.transform_check(name, transform)
        except (PolarsError, DefinitionError, StepError, ValueError, ImportError, OSError) as error:
            self.report(name, error, transform.blamed if isinstance(transform, BaseLazyTransform) else "")
            return False
        return True

    def trial(self, name: str, transform: BaseTransform) -> dict[str, pl.LazyFrame | ModelSpec]:
        """What a transform makes of empty tables."""
        inputs = transform.inputs.items()
        trial = Trial(
            context=self.workspace.context,
            frames={
                port: pl.LazyFrame(schema=self.schemas[dataset]) for port, dataset in inputs if dataset in self.schemas
            },
            models={port: self.models[dataset] for port, dataset in inputs if dataset in self.models},
        )
        try:
            return transform.check(trial)
        finally:
            if trial.stages:
                self.ops[name] = [shown(schema) for schema in trial.stages]

    def transform_check(self, name: str, transform: BaseTransform) -> None:
        """Ask the transform what it makes of empty tables. The last snapshot tells what only a build can know."""
        kinds = self.workspace.project.kinds
        # A dataset whose own definition is broken has no kind.
        known = all(dataset in self.schemas for dataset in transform.inputs.values() if kinds.get(dataset) != "model")
        outputs = self.trial(name, transform) if known else {}
        for port, dataset in transform.outputs.items():
            found, manifest = outputs.get(port), self.workspace.snapshot(dataset)
            if manifest and manifest.model:
                self.models[dataset] = manifest.model
            elif isinstance(found, ModelSpec):
                self.models[dataset] = found
            elif found is not None:
                # Running the plan on no rows finds type errors that the schema does not show.
                found.collect()
                self.schemas[dataset] = found.collect_schema()
            elif manifest and manifest.output:
                self.schemas[dataset] = self.workspace.store.scan(manifest).collect_schema()
                self.remembered.append(dataset)

    def dataset_check(self, name: str) -> None:
        """The checks of a dataset, and whether it can be written where it lives."""
        project, context = self.workspace.project, self.workspace.context
        spec = project.datasets[name]
        if spec.external and name in project.origins and spec.connection not in context.connections:
            message = f"{spec.connection} has no binding in {context.environment}, so {name} cannot be written here"
            self.diagnostics.append(
                project.diagnostic(name, message, "connection", severity="warning", code="no_binding")
            )
        for key in spec.keys if name in self.schemas else []:
            if key not in self.schemas[name]:
                self.report(name, DefinitionError(column_missing(key, self.schemas[name])), "keys")
        for index, check in enumerate(spec.checks if name in self.schemas else []):
            known = [dataset for dataset in (name, check.reference()) if dataset in self.schemas]
            tables = {dataset: pl.LazyFrame(schema=self.schemas[dataset]) for dataset in known if dataset}
            try:
                aggregate(tables[name], {"check": check}, context)
                check.trial(Subject(tables[name], context, references=tables))
            except (PolarsError, DefinitionError) as error:
                self.report(name, error, f"checks.{index}.{check.tag()}")


def project_check(workspace: Workspace) -> Checked:
    return Checker(workspace).run()
