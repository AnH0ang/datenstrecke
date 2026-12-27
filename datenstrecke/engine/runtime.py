"""Runs one task from a payload file, inside the project environment.

This is the only engine code that runs project code on the server. The payload names snapshots by
location and never holds data or secrets. Secrets arrive as environment variables.
"""

import json
import logging
import os
import sys
import traceback
from contextlib import suppress
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.check import project_check
from datenstrecke.engine.connections import Connection
from datenstrecke.engine.errors import DefinitionError, StepError, message_of
from datenstrecke.engine.executor import step_run
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.flowtest import flow_tests_run
from datenstrecke.engine.plan import Plan, plan_create
from datenstrecke.engine.project import files_read, project_load
from datenstrecke.engine.store import Store
from datenstrecke.engine.tracking import Tracker
from datenstrecke.engine.transforms import LazyTransform
from datenstrecke.engine.transforms.query import Query
from datenstrecke.engine.workspace import Workspace

PAYLOAD = "DATENSTRECKE_PAYLOAD"


class PreviewRequest(BaseModel):
    node: str
    """A dataset, for its rows, or a transform, for what it would write."""
    output: str = ""
    """For a transform: the output port. Empty is the first one."""
    ops: int | None = None
    """For a query transform: how many ops to apply. None applies all."""
    rows: int = 1_000
    limit: int = 100_000
    violations: int | None = None
    """The index of a check whose failing rows are wanted."""


class PreviewAnswer(BaseModel):
    """What is known about the rows of a preview."""

    rows: int = 0
    limit: int
    sampled: bool = False
    """Whether they were computed from the first rows of the inputs."""
    total: int | None = None
    outputs: list[str] = []
    output: str = ""


class Payload(BaseModel):
    task: Literal["node", "plan", "inspect", "preview", "browse", "test", "session"]
    project: str
    checkout: str
    store: str
    environment: str
    run_date: date
    params: dict[str, Any] = {}
    connections: dict[str, dict[str, Any]] = {}
    current: dict[str, str] = {}
    overrides: dict[str, str] = {}
    """Unsaved text of YAML files, by path."""
    tracking_uri: str = ""
    workspace: str = ""
    commit: str = ""
    targets: list[str] = []
    force: bool = False
    plan: Plan | None = None
    node: str = ""
    preview: PreviewRequest | None = None
    connection: str = ""
    prefix: str = ""
    result: str
    """Where the runtime writes its answer as JSON."""
    frame: str = ""
    """Where a preview writes its rows as an Arrow stream."""

    def store_open(self) -> Store:
        return Store(self.store, self.project)

    def tracker(self) -> Tracker:
        return Tracker(uri=self.tracking_uri, workspace=self.workspace or None)


def secret_name(connection: str, field: str) -> str:
    return f"DATENSTRECKE_SECRET_{connection}_{field}".upper()


@dataclass(frozen=True)
class Runtime:
    """Answers the task of a payload. The task `plan` is the method `run_plan`, and so on."""

    payload: Payload

    @cached_property
    def workspace(self) -> Workspace:
        payload, root = self.payload, Path(self.payload.checkout)
        project = project_load({**files_read(root), **payload.overrides}, root)
        context = Context(
            run_date=payload.run_date,
            environment=payload.environment,
            params=project.manifest.values(payload.environment, payload.params) if project.manifest else {},
            connections=self.connections(),
            root=root,
        )
        return Workspace(project, context, payload.store_open(), payload.tracker(), payload.current)

    def connections(self) -> dict[str, Connection]:
        """Bindings from the payload, with their secrets from the environment."""
        found = {}
        for name, values in self.payload.connections.items():
            keys = {field: secret_name(name, field) for field in Connection.registry[values["type"]].secrets}
            secrets = {field: os.environ[key] for field, key in keys.items() if key in os.environ}
            found[name] = Connection.parse({**values, **secrets})
        return found

    def run(self) -> dict[str, Any]:
        return getattr(self, f"run_{self.payload.task}")()

    def run_node(self) -> dict[str, Any]:
        plan, node = self.payload.plan, self.payload.node
        assert plan
        workspace = self.workspace.under(plan.fingerprints())
        result = step_run(workspace, plan.step(node), commit=self.payload.commit, forced=plan.forced(node))
        return result.model_dump(mode="json")

    def run_plan(self) -> dict[str, Any]:
        errors = self.workspace.project.errors
        if errors:
            more = f" and {len(errors) - 1} more" if len(errors) > 1 else ""
            raise DefinitionError(f"{errors[0].file}:{errors[0].line}: {errors[0].message}{more}")
        return plan_create(self.workspace, self.payload.targets, force=self.payload.force).model_dump(mode="json")

    def run_inspect(self) -> dict[str, Any]:
        """Diagnostics and schemas, and the state of every step: what is current and why the rest is stale."""
        project = self.workspace.project
        steps: dict[str, Any] = {}
        if not project.errors:
            # A step that runs only on request is shown as if it had been asked for.
            on_request = [name for name in project.order if project.explicit(name)]
            with suppress(DefinitionError, StepError, OSError):
                asked = plan_create(self.workspace, on_request).steps if on_request else []
                normal = plan_create(self.workspace, []).steps
                steps = {step.node: step for step in asked} | {step.node: step for step in normal}
                steps |= {step.node: step for step in asked if step.node in on_request}
        states = {name: step.model_dump(mode="json", exclude={"parts"}) for name, step in steps.items()}
        return {**project_check(self.workspace).model_dump(mode="json"), "steps": states}

    def run_preview(self) -> dict[str, Any]:
        request, project = self.payload.preview, self.workspace.project
        assert request
        if request.node not in project.needs:
            own = [item.message for item in project.diagnostics if item.node == request.node]
            raise DefinitionError(own[0] if own else f"No dataset or transform {request.node}")
        plan = plan_create(self.workspace, [request.node])
        workspace = self.workspace.under(plan.fingerprints(), request.limit)
        if request.violations is not None:
            frame, answer = self.violations(workspace, request, request.violations)
        elif request.node in project.transforms:
            frame, answer = self.preview_transform(workspace, request)
        else:
            frame, answer = self.preview_dataset(workspace, request)
        found = frame.head(request.rows).collect()
        files = workspace.store.files
        files.makedirs(self.payload.frame.rsplit("/", 1)[0], exist_ok=True)
        with files.open(self.payload.frame, "wb") as file:
            found.write_ipc_stream(file, compat_level=pl.CompatLevel.oldest())
        return answer.model_copy(update={"rows": found.height}).model_dump(mode="json")

    def preview_transform(self, workspace: Workspace, request: PreviewRequest) -> tuple[pl.LazyFrame, PreviewAnswer]:
        """What a transform would write to one of its outputs."""
        transform = workspace.project.transforms[request.node]
        if not isinstance(transform, LazyTransform):
            raise StepError(f"A {transform.type} transform shows no rows. Open what it writes")
        if isinstance(transform, Query):
            transform = transform.model_copy(update={"ops": transform.ops[: request.ops]})
        frames = workspace.compile(request.node, transform)
        port = request.output if request.output in frames else next(iter(frames))
        return frames[port], PreviewAnswer(limit=request.limit, sampled=True, outputs=list(frames), output=port)

    def preview_dataset(self, workspace: Workspace, request: PreviewRequest) -> tuple[pl.LazyFrame, PreviewAnswer]:
        """The rows of a snapshot, or what the dataset would hold as long as there is none."""
        name, project = request.node, workspace.project
        if project.kinds[name] == "model":
            raise StepError(f"{name} is a model and has no rows to show")
        manifest = workspace.snapshot_planned(name) if project.stored(name) else None
        total = manifest.rows if manifest else None
        return workspace.frame(name), PreviewAnswer(limit=request.limit, sampled=manifest is None, total=total)

    def violations(
        self, workspace: Workspace, request: PreviewRequest, index: int
    ) -> tuple[pl.LazyFrame, PreviewAnswer]:
        """The rows of the newest snapshot that break a check, also when its pointer never moved."""
        manifest = workspace.snapshot_planned(request.node)
        if manifest is None or manifest.output is None:
            raise StepError(f"{request.node} has no snapshot with this definition")
        check = workspace.project.datasets[request.node].checks[index]
        rows = check.violations(workspace.store.scan(manifest), workspace.context)
        if rows is None:
            raise StepError(f"A {check.tag()} check looks at the whole snapshot, not at single rows")
        return rows, PreviewAnswer(limit=request.rows)

    def run_browse(self) -> dict[str, Any]:
        connection = self.connections()[self.payload.connection]
        return {"entries": [entry.model_dump(mode="json") for entry in connection.browse(self.payload.prefix)]}

    def run_test(self) -> dict[str, Any]:
        return {"tests": [result.model_dump(mode="json") for result in flow_tests_run(self.workspace)]}


def main(path: str) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    payload = Payload.model_validate_json(Path(path).read_text())
    try:
        answer = {"ok": True, "value": Runtime(payload).run()}
    except (DefinitionError, StepError, ValueError, pl.exceptions.PolarsError, ImportError) as error:
        answer = {"ok": False, "error": message_of(error), "retryable": False}
    except Exception as error:
        traceback.print_exc()
        answer = {"ok": False, "error": message_of(error), "retryable": isinstance(error, OSError)}
    Path(payload.result).write_text(json.dumps(answer))


if __name__ == "__main__":
    main(sys.argv[1])
