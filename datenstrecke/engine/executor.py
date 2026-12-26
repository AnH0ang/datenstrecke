"""Runs a finished plan: write the snapshots, check them, write what lives outside the store, move the pointers."""

import logging
import resource
import sys
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import replace
from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.checks import CheckResult
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.learning import Model
from datenstrecke.engine.plan import Plan, Step
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.tracking import ModelManifest
from datenstrecke.engine.transforms import DATA, EagerTransform, Execution, LazyTransform
from datenstrecke.engine.transforms.base import Report
from datenstrecke.engine.transforms.python import Python
from datenstrecke.engine.verify import checks_run
from datenstrecke.engine.workspace import Workspace

logger = logging.getLogger("datenstrecke")

type Status = Literal["built", "reused", "kept", "inlined", "waiting", "failed", "skipped"]


class StepResult(BaseModel):
    node: str
    status: Status
    fingerprint: str = ""
    reason: str = ""
    rows: int | None = None
    duration: float = 0
    peak_memory: int | None = None
    error: str = ""
    checks: list[CheckResult] = []
    """The results of every data node of the step. Each names its data node."""
    retryable: bool = False
    """The infrastructure failed, not the definition."""


def peak_memory() -> int:
    """Bytes. macOS reports bytes and Linux kilobytes."""
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return used if sys.platform == "darwin" else used * 1024


def trained_on(workspace: Workspace, step: Step) -> str:
    """The dataset a model learns from, as `data@fingerprint`: the input `data`, or else the first dataset."""
    transform = workspace.project.transforms[step.node]
    datasets = [data for data in transform.inputs.values() if workspace.project.kinds[data] == "dataset"]
    data = transform.inputs.get(DATA) or next(iter(datasets), "")
    return f"{data}@{workspace.fingerprints.get(data, '')}" if data else ""


def tags_of(workspace: Workspace, step: Step, commit: str) -> dict[str, str]:
    tags = {
        "datenstrecke.input": trained_on(workspace, step),
        "datenstrecke.transform": step.node,
        "datenstrecke.fingerprint": step.fingerprint,
        "datenstrecke.commit": commit,
        "datenstrecke.lock": workspace.project.lock_hash,
        "datenstrecke.environment": workspace.context.environment,
    }
    return {key: value for key, value in tags.items() if value}


def step_build(workspace: Workspace, step: Step, commit: str = "") -> dict[str, Manifest]:
    """Compute one step and write a snapshot for each of its data nodes.

    The manifests come last, so a crash leaves nothing visible.
    """
    started = time.monotonic()
    project, store, context = workspace.project, workspace.store, workspace.context
    transform = project.transforms.get(step.node)
    attempt = uuid.uuid4().hex[:8]
    found: dict[str, Manifest] = {}

    def keep(
        data: str,
        frame: pl.LazyFrame | pl.DataFrame | None = None,
        *,
        model: ModelManifest | None = None,
        metrics: dict[str, float] | None = None,
        report: Report | None = None,
    ) -> None:
        output = store.write(data, step.fingerprint, frame.lazy(), attempt) if frame is not None else None
        found[data] = Manifest(
            node=data,
            # What a Python function returns is known for sure only now.
            kind="model" if model else project.kinds[data],
            transform=step.node if transform else "",
            type=step.type,
            fingerprint=step.fingerprint,
            parts=step.parts,
            commit=commit,
            run_date=context.run_date.isoformat(),
            output=output,
            model=model,
            metrics=metrics or {},
            report=report,
        )

    if transform is None:
        keep(step.node, project.data[step.node].scan(context))
    else:
        frames, models = workspace.inputs(step.node)
        execution = Execution(
            node=step.node,
            outputs=transform.outputs,
            fingerprint=step.fingerprint,
            frames=frames,
            models=models,
            context=context,
            tracker=workspace.tracker,
            tags=tags_of(workspace, step, commit),
        )
        if isinstance(transform, EagerTransform):
            outcome = transform.run(execution)
            data = next(iter(transform.outputs.values()))
            keep(data, outcome.frame, model=outcome.model, metrics=outcome.metrics, report=outcome.report)
        elif isinstance(transform, Python):
            for port, result in transform.call(frames, replace(context, models=models)).items():
                data = transform.outputs[port]
                if isinstance(result, Model):
                    logged = python_model(execution, data, result)
                    keep(data, model=logged, metrics=result.metrics)
                else:
                    keep(data, result)
        elif isinstance(transform, LazyTransform):
            for port, frame in workspace.compile(step.node, transform).items():
                if project.stored(transform.outputs[port]):
                    keep(transform.outputs[port], frame)
    for manifest in found.values():
        manifest.duration = time.monotonic() - started
        manifest.peak_memory = peak_memory()
    for manifest in found.values():
        store.manifest_put(manifest)
    return found


def python_model(execution: Execution, data: str, model: Model) -> ModelManifest:
    """A model that a Python function returns is logged, versioned and gated like one of a train transform."""
    frame = next(iter(execution.frames.values())).select([*model.features, model.target]).collect()
    if not model.schema:
        model.schema = {name: str(frame.schema[name]) for name in model.features}
    return execution.tracker.model_log(
        name=data,
        model=model,
        frame=frame,
        trained_on=execution.tags.get("datenstrecke.input", ""),
        tags=execution.tags,
    )


def places_write(workspace: Workspace, step: Step, manifests: dict[str, Manifest], forced: bool) -> None:
    """Write the new snapshots of external data nodes to their connections. A pointer that is there says it was done."""
    for data, manifest in manifests.items():
        spec = workspace.project.data[data]
        if spec.external and (forced or workspace.current.get(data) != step.fingerprint):
            spec.write(workspace.store.scan(manifest), workspace.context)


def step_run(
    workspace: Workspace, step: Step, *, commit: str = "", approved: frozenset[str] = frozenset(), forced: bool = False
) -> StepResult:
    """One step: build or reuse its snapshots, check them, then write what lives outside the store.

    The caller moves the pointers. `approved` names the data nodes that a person has approved.
    """
    started = time.monotonic()
    result = StepResult(node=step.node, status="failed", fingerprint=step.fingerprint, reason=step.reason)
    project, store = workspace.project, workspace.store
    try:
        stored = [output for output in step.outputs if project.stored(output)]
        found = {output: store.manifest_get(output, step.fingerprint) for output in stored}
        manifests = {output: manifest for output, manifest in found.items() if manifest}
        built = step.action != "reuse" or len(manifests) < len(stored)
        if built:
            manifests = step_build(workspace, step, commit)
        checks = [
            check
            for data, manifest in manifests.items()
            for check in checks_run(
                project=project,
                manifest=manifest,
                context=workspace.context,
                store=store,
                current=workspace.current,
                approved=data in approved,
            )
        ]
        failed = [check for check in checks if check.status == "failed" and check.severity == "error"]
        waiting = [check for check in checks if check.status == "waiting"]
        if not failed and not waiting:
            places_write(workspace, step, manifests, forced)
    except (DefinitionError, StepError) as error:
        return result.model_copy(update={"error": str(error), "duration": time.monotonic() - started})
    except Exception as error:
        logger.error(traceback.format_exc())
        return result.model_copy(
            update={
                "error": f"{type(error).__name__}: {str(error).splitlines()[0] if str(error) else ''}".strip(": "),
                "duration": time.monotonic() - started,
                "retryable": isinstance(error, OSError),
            }
        )
    status: Status = "failed" if failed else "waiting" if waiting else "built" if built else "reused"
    names = ", ".join(f"{check.node} {check.index}:{check.type}" for check in failed)
    counts = [manifest.rows for manifest in manifests.values() if manifest.rows is not None]
    memory = [manifest.peak_memory for manifest in manifests.values() if manifest.peak_memory]
    return result.model_copy(
        update={
            "status": status,
            "rows": sum(counts) if counts else None,
            "duration": time.monotonic() - started,
            "peak_memory": max(memory, default=None) if built else None,
            "checks": checks,
            "error": f"checks failed: {names}; pointer not moved" if failed else "",
        }
    )


def plan_run(
    workspace: Workspace,
    plan: Plan,
    *,
    publish: Callable[[str, str], None],
    report: Callable[[StepResult], None] = lambda result: None,
    approved: frozenset[str] = frozenset(),
    commit: str = "",
) -> list[StepResult]:
    """The local executor: every step in dependency order, in this process. `publish` moves one pointer."""
    results: dict[str, StepResult] = {}
    good = {"built", "reused", "kept", "inlined"}
    for step in plan.steps:
        if step.action in ("inline", "keep"):
            status: Status = "inlined" if step.action == "inline" else "kept"
            result = StepResult(node=step.node, status=status, fingerprint=step.fingerprint, reason=step.reason)
        elif any(results[need].status not in good for need in step.needs):
            result = StepResult(node=step.node, status="skipped", reason="upstream failed")
        elif step.settled:
            result = StepResult(node=step.node, status="reused", fingerprint=step.fingerprint, reason=step.reason)
        else:
            forced = plan.force and step.node in plan.targets
            result = step_run(workspace, step, commit=commit, approved=approved, forced=forced)
            if result.status in good:
                for output in step.outputs:
                    if workspace.project.stored(output):
                        publish(output, step.fingerprint)
                        workspace.current[output] = step.fingerprint
        results[step.node] = result
        report(result)
    return list(results.values())
