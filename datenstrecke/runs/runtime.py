"""Runs one task from a payload file, inside the project environment.

This is the only engine code that runs project code on the server. The payload names snapshots by
location and never holds data or secrets. Secrets arrive as environment variables.
"""

import io
import json
import logging
import sys
import traceback
from contextlib import suppress
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.connections.types import BaseConnection
from datenstrecke.connections.types.looks import file_look
from datenstrecke.connections.types.missing import MissingConnection
from datenstrecke.connections.types.shared import SHARED, SharedDatasets
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.expressions import Context
from datenstrecke.core.messages import message_of
from datenstrecke.flows.check import project_check
from datenstrecke.flows.flowtest import flow_tests_run
from datenstrecke.flows.loading import files_read, project_load
from datenstrecke.flows.plugins import broken_shown
from datenstrecke.flows.preview import preview_read
from datenstrecke.flows.profile import profile_read
from datenstrecke.registry.questions import BaseQuestion
from datenstrecke.reports.reading import draft_read, report_read
from datenstrecke.runs.executor import step_run
from datenstrecke.runs.payload import Payload, secrets_read
from datenstrecke.runs.plan import plan_create
from datenstrecke.runs.watching import watch_look
from datenstrecke.runs.workspace import Workspace


@dataclass(frozen=True)
class Runtime:
    """Answers the task of a payload."""

    payload: Payload

    @cached_property
    def workspace(self) -> Workspace:
        payload, root = self.payload, Path(self.payload.checkout)
        project = project_load({**files_read(root), **payload.overrides}, root)
        context = Context(
            run_date=payload.run_date,
            environment=payload.environment,
            params=project.manifest.values(payload.environment, payload.params) if project.manifest else {},
            connections=self.connections,
            root=root,
        )
        return Workspace(project, context, payload.store_open(), payload.tracker(), payload.current)

    @cached_property
    def connections(self) -> dict[str, BaseConnection]:
        """Bindings from the payload, with their secrets from the environment."""
        found: dict[str, Any] = {SHARED: SharedDatasets(snapshots=self.payload.shared)}
        for name, values in self.payload.connections.items():
            if values.get("refusal"):
                found[name] = MissingConnection(values["refusal"])
                continue
            if values["type"] not in BaseConnection.registry:
                found[name] = MissingConnection(f"Unknown connection type {values['type']}{broken_shown()}")
                continue
            known = BaseConnection.registry[values["type"]].secrets
            secrets = {field: value for field, value in secrets_read(name).items() if field in known}
            found[name] = BaseConnection.parse({**values, **secrets})
        return found

    def run(self) -> dict[str, Any]:
        try:
            return self.answer()
        finally:
            for connection in self.connections.values():
                connection.close()

    def answer(self) -> dict[str, Any]:
        match self.payload.task:
            case "node":
                return self.run_node()
            case "plan":
                return self.run_plan()
            case "inspect":
                return self.run_inspect()
            case "preview":
                return self.run_preview()
            case "profile":
                return self.run_profile()
            case "explore":
                return self.run_explore()
            case "ask":
                return self.run_ask()
            case "browse":
                return self.run_browse()
            case "look":
                return self.run_look()
            case "test":
                return self.run_test()
            case "watch":
                return self.run_watch()
            case "report":
                return self.run_report()
            case "draft":
                return self.run_draft()
            case "session":
                raise ValueError("A notebook reads the payload of its session itself")

    def run_node(self) -> dict[str, Any]:
        plan, node = self.payload.plan, self.payload.node
        assert plan
        workspace = self.workspace.under(plan.fingerprints())
        result = step_run(workspace, plan.step(node), commit=self.payload.commit)
        return result.model_dump(mode="json")

    def run_plan(self) -> dict[str, Any]:
        errors = self.workspace.project.errors
        if errors:
            more = f" and {len(errors) - 1} more" if len(errors) > 1 else ""
            raise DefinitionError(f"{errors[0].located}{more}")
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
        assert self.payload.preview
        frame, answer = preview_read(self.workspace, self.payload.preview)
        self.rows_write(frame)
        return answer.model_dump(mode="json")

    def run_explore(self) -> dict[str, Any]:
        exploration = self.payload.exploration
        assert exploration
        found = exploration.explore(self.workspace)
        if found.rows is not None:
            self.rows_write(found.rows)
        if found.plan is not None:
            self.workspace.store.rows_sink(self.payload.frame, found.plan)
        return {**found.values(), "datasets": exploration.datasets_read(self.workspace)}

    def run_report(self) -> dict[str, Any]:
        return values_of(report_read(self.workspace, self.payload.report, self.payload.choices))

    def run_draft(self) -> dict[str, Any]:
        return values_of(draft_read(self.workspace, self.payload.items))

    def rows_write(self, rows: pl.DataFrame) -> None:
        buffer = io.BytesIO()
        rows.write_ipc_stream(buffer, compat_level=pl.CompatLevel.oldest())
        self.workspace.store.write(self.payload.frame, buffer.getvalue())

    def run_profile(self) -> dict[str, Any]:
        assert self.payload.preview
        return values_of(profile_read(self.workspace, self.payload.preview))

    def run_browse(self) -> dict[str, Any]:
        connection = self.connections[self.payload.connection]
        return {"entries": [entry.model_dump(mode="json") for entry in connection.browse(self.payload.prefix)]}

    def run_look(self) -> dict[str, Any]:
        assert self.payload.place
        place = self.payload.place.filled(self.workspace.context)
        return file_look(self.connections[self.payload.connection], place).model_dump(mode="json")

    def run_ask(self) -> dict[str, Any]:
        return BaseQuestion.parse(self.payload.question).answer(self.workspace)

    def run_watch(self) -> dict[str, Any]:
        return watch_look(self.workspace, self.payload.trigger).model_dump(mode="json")

    def run_test(self) -> dict[str, Any]:
        results = flow_tests_run(self.workspace, self.payload.overrides)
        return {"tests": [result.model_dump(mode="json") for result in results]}


def values_of(answer: BaseModel) -> dict[str, Any]:
    """An answer as JSON holds it, with null for what is infinite or no number."""
    return json.loads(answer.model_dump_json())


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
