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

from pydantic import BaseModel

from datenstrecke.checks import CheckResult
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.runs.fingerprint import fingerprint_of
from datenstrecke.runs.plan import Plan, Step
from datenstrecke.runs.rereading import files_read
from datenstrecke.runs.verify import checks_run
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.transforms import Execution, Outcome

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
    """The results of every dataset of the step. Each names its dataset."""
    retryable: bool = False
    """The infrastructure failed, not the definition."""


def step_compute(workspace: Workspace, step: Step, commit: str) -> dict[str, Outcome]:
    """What a step leaves in each of its datasets."""
    project, transform = workspace.project, workspace.project.transforms.get(step.node)
    if transform is None and project.datasets[step.node].incremental:
        frame, reading = files_read(workspace, step.node, whole=step.forced)
        return {step.node: Outcome(frame, reading=reading)}
    if transform is None:
        return {step.node: Outcome(workspace.read(step.node))}
    learned = project.learned(step.node)
    tags = {
        "datenstrecke.input": f"{learned}@{workspace.planned.get(learned, '')}" if learned else "",
        "datenstrecke.transform": step.node,
        "datenstrecke.fingerprint": step.fingerprint,
        "datenstrecke.commit": commit,
        "datenstrecke.lock": project.lock_hash,
        "datenstrecke.environment": workspace.context.environment,
    }
    frames, context = workspace.inputs(step.node)
    execution = Execution(context, frames, workspace.tracker, {name: value for name, value in tags.items() if value})
    return {transform.outputs[port]: outcome for port, outcome in transform.run(execution).items()}


def step_build(workspace: Workspace, step: Step, commit: str) -> dict[str, Manifest]:
    """Compute one step and write a snapshot for each of its datasets.

    The manifests come last, so a crash leaves nothing visible.
    """
    started, attempt = time.monotonic(), uuid.uuid4().hex[:8]
    project, store = workspace.project, workspace.store
    outcomes = {
        dataset: outcome for dataset, outcome in step_compute(workspace, step, commit).items() if dataset in step.stored
    }
    outputs = {
        dataset: store.rows_write(dataset, step.fingerprint, outcome.frame, attempt)
        for dataset, outcome in outcomes.items()
        if outcome.frame is not None
    }
    for dataset, outcome in outcomes.items():
        if outcome.sample is not None:
            store.sample_put(dataset, step.fingerprint, outcome.sample)
        if outcome.reading is not None:
            store.reading_put(dataset, step.fingerprint, outcome.reading)
    # macOS reports bytes and Linux kilobytes.
    memory = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    manifests = {
        dataset: Manifest(
            node=dataset,
            # What a Python function returns is known for sure only now.
            kind="model" if outcome.model else project.kinds[dataset],
            transform=step.node if step.node in project.transforms else "",
            type=step.type,
            fingerprint=step.fingerprint,
            parts=step.parts,
            duration=time.monotonic() - started,
            peak_memory=memory,
            commit=commit,
            run_date=workspace.context.run_date.isoformat(),
            output=outputs.get(dataset),
            model=outcome.model,
            metrics=outcome.metrics,
            report=outcome.report,
            files=outcome.reading.count if outcome.reading else None,
        )
        for dataset, outcome in outcomes.items()
    }
    for manifest in manifests.values():
        store.manifest_put(manifest)
    return manifests


def versions_of(workspace: Workspace, manifest: Manifest) -> dict[str, str]:
    """The versions of the models that a snapshot was made with."""
    found = {name: workspace.store.manifest_get(name, own) for name, own in manifest.parts.inputs.items() if own}
    return {name: source.model.version for name, source in found.items() if source and source.model}


def step_run(
    workspace: Workspace, step: Step, *, commit: str = "", approved: frozenset[str] = frozenset()
) -> StepResult:
    """One step: build or reuse its snapshots, check them, then write what lives outside the store.

    The caller moves the pointers. `approved` names the datasets that a person has approved.
    """
    started = time.monotonic()
    result = StepResult(node=step.node, status="failed", fingerprint=step.fingerprint, reason=step.reason)
    try:
        found = {output: workspace.store.manifest_get(output, step.fingerprint) for output in step.stored}
        manifests = {output: manifest for output, manifest in found.items() if manifest}
        built = step.action != "reuse" or len(manifests) < len(step.stored)
        if built:
            manifests = step_build(workspace, step, commit)
        for dataset, manifest in manifests.items():
            result.checks += checks_run(workspace, manifest, approved=dataset in approved)
        failed = [f"{check.node} {check.index}:{check.type}" for check in result.checks if check.blocks]
        waiting = any(check.status == "waiting" for check in result.checks)
        # The checks learn only from what becomes current. Bad data that is stopped every day must not seem usual.
        for dataset, manifest in manifests.items() if not waiting else ():
            own = [check for check in result.checks if check.node == dataset]
            versions = versions_of(workspace, manifest)
            workspace.store.history_put(workspace.context.environment, manifest, own, versions, stopped=bool(failed))
        # A dataset that is read from its connection keeps a snapshot at most. Its source is never written.
        writes = step.node in workspace.project.transforms and not failed and not waiting
        for dataset, manifest in manifests.items() if writes else ():
            spec = workspace.project.datasets[dataset]
            # A pointer that is there says that the place was written.
            if spec.external and (built or workspace.current.get(dataset) != step.fingerprint):
                spec.write(workspace.store.scan(manifest), workspace.context)
        if step.parts.rebuilt and not failed and not waiting:
            first = fingerprint_of(step.parts.model_copy(update={"rebuilt": ""}))
            for dataset in manifests:
                workspace.store.rebuilt_put(dataset, first, step.parts.rebuilt)
        counts = [manifest.rows for manifest in manifests.values() if manifest.rows is not None]
        result.rows = sum(counts) if counts else None
        result.peak_memory = next(iter(manifests.values())).peak_memory if built else None
        result.error = f"checks failed: {', '.join(failed)}; pointer not moved" if failed else ""
        result.status = "failed" if failed else "waiting" if waiting else "built" if built else "reused"
    except (DefinitionError, StepError) as error:
        result.error = str(error)
    except Exception as error:
        logging.getLogger("datenstrecke").error(traceback.format_exc())
        first = str(error).split("\n")[0]
        result.error = f"{type(error).__name__}: {first}".strip(": ")
        result.retryable = isinstance(error, OSError)
    finally:
        workspace.connections_close()
    result.duration = time.monotonic() - started
    return result


def plan_run(
    workspace: Workspace,
    plan: Plan,
    *,
    publish: Callable[[str, str], None],
    report: Callable[[StepResult], None] = lambda result: None,
    approved: frozenset[str] = frozenset(),
) -> list[StepResult]:
    """The local executor: every step in dependency order, in this process. `publish` moves one pointer."""
    workspace = replace(workspace.under(plan.fingerprints()), current=dict(workspace.current))
    results: dict[str, StepResult] = {}
    good = {"built", "reused", "kept", "inlined"}
    settled: dict[str, Status] = {"inline": "inlined", "keep": "kept", "reuse": "reused"}
    for step in plan.steps:
        result = StepResult(node=step.node, status="skipped", reason="upstream failed")
        if all(results[need].status in good for need in step.needs):
            if step.settled:
                result.status, result.fingerprint, result.reason = settled[step.action], step.fingerprint, step.reason
            else:
                result = step_run(workspace, step, approved=approved)
                for output in step.stored if result.status in good else []:
                    publish(output, step.fingerprint)
                    workspace.current[output] = step.fingerprint
        results[step.node] = result
        report(result)
    return list(results.values())
