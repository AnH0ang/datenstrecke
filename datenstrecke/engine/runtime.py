"""Runs one task from a payload file, inside the project environment.

This is the only engine code that runs project code on the server. The payload names snapshots by
location and never holds data or secrets. Secrets arrive as environment variables.
"""

import json
import logging
import os
import sys
import traceback
from datetime import date
from pathlib import Path
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.check import message_of, project_check
from datenstrecke.engine.connections import Connection
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.executor import step_run
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import member_adapter
from datenstrecke.engine.flowtest import flow_tests_run
from datenstrecke.engine.plan import Plan, plan_create
from datenstrecke.engine.project import Project, files_read, project_load
from datenstrecke.engine.store import Store
from datenstrecke.engine.tracking import Tracker
from datenstrecke.engine.transforms import LazyTransform
from datenstrecke.engine.transforms.query import Query
from datenstrecke.engine.workspace import Workspace

PAYLOAD = "DATENSTRECKE_PAYLOAD"
CONNECTION = member_adapter(Connection)


class PreviewRequest(BaseModel):
    node: str
    """A data node, for its rows, or a transform, for what it would write."""
    output: str = ""
    """For a transform: the output port. Empty is the first one."""
    ops: int | None = None
    """For a query transform: how many ops to apply. None applies all."""
    rows: int = 1_000
    limit: int = 100_000
    violations: int | None = None
    """The index of a check whose failing rows are wanted."""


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


def secret_name(connection: str, field: str) -> str:
    return f"DATENSTRECKE_SECRET_{connection}_{field}".upper()


def connections_read(given: dict[str, dict[str, Any]]) -> dict[str, Connection]:
    """Bindings from the payload, with their secrets from the environment."""
    found = {}
    for name, values in given.items():
        secrets = Connection.registry[values["type"]].secrets  # type: ignore[attr-defined]
        filled = {field: os.environ[key] for field in secrets if (key := secret_name(name, field)) in os.environ}
        found[name] = CONNECTION.validate_python({**values, **filled})
    return found


class Runtime:
    def __init__(self, payload: Payload) -> None:
        self.payload = payload
        self.root = Path(payload.checkout)
        self.store = Store(payload.store, payload.project)
        self.tracker = Tracker(uri=payload.tracking_uri, workspace=payload.workspace or None)

    def project(self) -> Project:
        return project_load({**files_read(self.root), **self.payload.overrides}, self.root)

    def context(self, project: Project) -> Context:
        given = self.payload.params
        values = project.manifest.values(self.payload.environment, given) if project.manifest else {}
        return Context(
            run_date=self.payload.run_date,
            environment=self.payload.environment,
            params=values,
            connections=connections_read(self.payload.connections),
            root=self.root,
        )

    def plan(self, project: Project, context: Context) -> Plan:
        return plan_create(
            project=project,
            context=context,
            store=self.store,
            current=self.payload.current,
            targets=self.payload.targets,
            force=self.payload.force,
        )

    def workspace(self, project: Project, context: Context, plan: Plan, limit: int | None = None) -> Workspace:
        return Workspace(
            project=project,
            context=context,
            store=self.store,
            tracker=self.tracker,
            fingerprints=plan.fingerprints(),
            current=dict(self.payload.current),
            limit=limit,
        )

    def run(self) -> dict[str, Any]:
        return getattr(self, f"run_{self.payload.task}")()

    def run_node(self) -> dict[str, Any]:
        project, plan = self.project(), self.payload.plan
        assert plan
        workspace = self.workspace(project, self.context(project), plan)
        node = self.payload.node
        forced = plan.force and node in plan.targets
        return step_run(workspace, plan.step(node), commit=self.payload.commit, forced=forced).model_dump(mode="json")

    def run_plan(self) -> dict[str, Any]:
        project = self.project()
        project_refuse(project)
        return self.plan(project, self.context(project)).model_dump(mode="json")

    def run_inspect(self) -> dict[str, Any]:
        """Diagnostics and schemas, and the state of every step: what is current and why the rest is stale."""
        project = self.project()
        context = self.context(project)
        checked = project_check(project, context, self.store, self.payload.current)
        steps: dict[str, dict[str, Any]] = {}
        if not project.broken:
            try:
                for target in [[], [name for name in project.order if project.explicit(name)]]:
                    self.payload.targets = target
                    if target or not steps:
                        for step in self.plan(project, context).steps:
                            if step.node not in steps or step.node in target:
                                steps[step.node] = step.model_dump(mode="json", exclude={"parts"})
            except (DefinitionError, StepError, OSError):
                steps = {}
        return {**checked.model_dump(mode="json"), "steps": steps}

    def run_preview(self) -> dict[str, Any]:
        request, project = self.payload.preview, self.project()
        assert request
        name = request.node
        if name not in project.data and name not in project.transforms:
            own = [item for item in project.diagnostics if item.node == name]
            raise DefinitionError(own[0].message if own else f"No data node or transform {name}")
        context = self.context(project)
        self.payload.targets = [name]
        plan = self.plan(project, context)
        if request.violations is not None:
            return self.violations(project, context, plan, request)
        workspace = self.workspace(project, context, plan, request.limit)
        manifest, ports, port = None, [], ""
        transform = project.transforms.get(name)
        if transform is not None:
            if not isinstance(transform, LazyTransform):
                raise StepError(f"A {transform.type} transform shows no rows. Open what it writes")
            if isinstance(transform, Query) and request.ops is not None:
                transform = transform.model_copy(update={"ops": transform.ops[: request.ops]})
            frames = workspace.compile(name, transform)
            ports = list(frames)
            port = request.output if request.output in frames else ports[0]
            frame = frames[port]
        elif project.kinds[name] == "model":
            raise StepError(f"{name} is a model and has no rows to show")
        else:
            manifest = workspace.manifest(name) if project.stored(name) else None
            writer = project.transforms.get(project.step_of(name))
            if manifest is None and writer is not None and not isinstance(writer, LazyTransform):
                raise StepError(f"{name} has no preview before its first build")
            frame = workspace.frame(name)
        found = frame.head(request.rows).collect()
        self.write(found)
        return {
            "rows": found.height,
            "limit": request.limit,
            "sampled": manifest is None,
            "total": manifest.output.rows if manifest and manifest.output else None,
            "outputs": ports,
            "output": port,
        }

    def violations(self, project: Project, context: Context, plan: Plan, request: PreviewRequest) -> dict[str, Any]:
        """The rows of the newest snapshot that break a check, also when its pointer never moved."""
        if request.node not in project.data:
            raise DefinitionError(f"No data node {request.node}")
        manifest = self.workspace(project, context, plan).manifest(request.node)
        if manifest is None or manifest.output is None:
            raise StepError(f"{request.node} has no snapshot with this definition")
        check = project.data[request.node].checks[request.violations or 0]
        rows = check.violations(self.store.scan(manifest), context)
        if rows is None:
            raise StepError(f"A {check.tag()} check looks at the whole snapshot, not at single rows")
        found = rows.head(request.rows).collect()
        self.write(found)
        return {
            "rows": found.height,
            "limit": request.rows,
            "sampled": False,
            "total": None,
            "outputs": [],
            "output": "",
        }

    def write(self, frame: pl.DataFrame) -> None:
        self.store.files.makedirs(self.payload.frame.rsplit("/", 1)[0], exist_ok=True)
        with self.store.files.open(self.payload.frame, "wb") as file:
            frame.write_ipc_stream(file, compat_level=pl.CompatLevel.oldest())

    def run_browse(self) -> dict[str, Any]:
        connection = connections_read(self.payload.connections)[self.payload.connection]
        return {"entries": [entry.model_dump(mode="json") for entry in connection.browse(self.payload.prefix)]}

    def run_test(self) -> dict[str, Any]:
        project = self.project()
        return {"tests": [result.model_dump(mode="json") for result in flow_tests_run(project, self.context(project))]}


def project_refuse(project: Project) -> None:
    errors = [item for item in project.diagnostics if item.severity == "error"]
    if errors:
        more = f" and {len(errors) - 1} more" if len(errors) > 1 else ""
        raise DefinitionError(f"{errors[0].file}:{errors[0].line}: {errors[0].message}{more}")


def main(path: str) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    payload = Payload.model_validate_json(Path(path).read_text())
    runtime = Runtime(payload)
    try:
        answer = {"ok": True, "value": runtime.run()}
    except (DefinitionError, StepError, ValueError, pl.exceptions.PolarsError, ImportError) as error:
        answer = {"ok": False, "error": message_of(error), "retryable": False}
    except Exception as error:
        traceback.print_exc()
        answer = {"ok": False, "error": message_of(error), "retryable": isinstance(error, OSError)}
    Path(payload.result).write_text(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
