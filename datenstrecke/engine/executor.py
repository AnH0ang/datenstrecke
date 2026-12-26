"""Runs a finished plan: write the snapshot, audit it, then publish it by moving the pointer."""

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

from datenstrecke.engine.checks import CheckResult
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.learning import Model
from datenstrecke.engine.nodes import EagerNode, Execution, LazyNode
from datenstrecke.engine.nodes.python import Python
from datenstrecke.engine.plan import Plan, Step
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.verify import checks_run
from datenstrecke.engine.workspace import Workspace

logger = logging.getLogger("datenstrecke")

type Status = Literal["built", "reused", "kept", "inlined", "waiting", "failed", "skipped"]


class NodeResult(BaseModel):
    node: str
    status: Status
    fingerprint: str = ""
    reason: str = ""
    rows: int | None = None
    duration: float = 0
    peak_memory: int | None = None
    error: str = ""
    checks: list[CheckResult] = []
    retryable: bool = False
    """The infrastructure failed, not the definition."""


def peak_memory() -> int:
    """Bytes. macOS reports bytes and Linux kilobytes."""
    used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return used if sys.platform == "darwin" else used * 1024


def tags_of(workspace: Workspace, step: Step, commit: str) -> dict[str, str]:
    node = workspace.project.nodes[step.node]
    reference = node.references().get("self", "")
    upstream = reference.split(".")[0]
    trained_on = f"{reference}@{workspace.fingerprints.get(upstream, '')}" if reference else ""
    tags = {
        "datenstrecke.input": trained_on,
        "datenstrecke.fingerprint": step.fingerprint,
        "datenstrecke.commit": commit,
        "datenstrecke.lock": workspace.project.lock_hash,
        "datenstrecke.environment": workspace.context.environment,
    }
    return {key: value for key, value in tags.items() if value}


def node_build(workspace: Workspace, step: Step, commit: str = "") -> Manifest:
    """Compute one node and write its snapshot. The manifest comes last, so a crash leaves nothing visible."""
    started = time.monotonic()
    node, store, context = workspace.project.nodes[step.node], workspace.store, workspace.context
    manifest = Manifest(
        node=step.node,
        type=node.type,
        fingerprint=step.fingerprint,
        parts=step.parts,
        commit=commit,
        run_date=context.run_date.isoformat(),
    )
    attempt = uuid.uuid4().hex[:8]
    frames, models = workspace.inputs(step.node)
    execution = Execution(
        node=step.node,
        fingerprint=step.fingerprint,
        frames=frames,
        models=models,
        context=context,
        tracker=workspace.tracker,
        tags=tags_of(workspace, step, commit),
    )
    if isinstance(node, EagerNode):
        outcome = node.run(execution)
        manifest = manifest.model_copy(
            update={
                "model": outcome.model,
                "metrics": outcome.metrics,
                "report": outcome.report,
                "receipt": outcome.receipt,
            }
        )
        if outcome.frame is not None:
            manifest.outputs[""] = store.write(step.node, step.fingerprint, "", outcome.frame.lazy(), attempt)
    elif isinstance(node, Python):
        results = node.call(frames, replace(context, models=models))
        for name, result in results.items():
            if isinstance(result, Model):
                manifest = python_model(execution, manifest, result)
            else:
                manifest.outputs[name] = store.write(step.node, step.fingerprint, name, result.lazy(), attempt)
    elif isinstance(node, LazyNode):
        for name, frame in workspace.compile(step.node, node).items():
            manifest.outputs[name] = store.write(step.node, step.fingerprint, name, frame, attempt)
    manifest.duration = time.monotonic() - started
    manifest.peak_memory = peak_memory()
    store.manifest_put(manifest)
    return manifest


def python_model(execution: Execution, manifest: Manifest, model: Model) -> Manifest:
    """A model that a Python step returns is logged, versioned and gated like one of a train node."""
    frame = next(iter(execution.frames.values())).select([*model.features, model.target]).collect()
    if not model.schema:
        model.schema = {name: str(frame.schema[name]) for name in model.features}
    logged = execution.tracker.model_log(
        name=execution.node,
        model=model,
        frame=frame,
        trained_on=execution.tags.get("datenstrecke.input", ""),
        tags=execution.tags,
    )
    return manifest.model_copy(update={"model": logged, "metrics": model.metrics})


def step_run(workspace: Workspace, step: Step, *, commit: str = "", approved: bool = False) -> NodeResult:
    """One step: build or reuse the snapshot, then run its checks. The caller moves the pointer."""
    started = time.monotonic()
    result = NodeResult(node=step.node, status="failed", fingerprint=step.fingerprint, reason=step.reason)
    try:
        manifest = workspace.store.manifest_get(step.node, step.fingerprint) if step.action == "reuse" else None
        built = manifest is None
        manifest = manifest or node_build(workspace, step, commit)
        checks = checks_run(
            project=workspace.project,
            manifest=manifest,
            context=workspace.context,
            store=workspace.store,
            current=workspace.current,
            approved=approved,
        )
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
    failed = [check for check in checks if check.status == "failed" and check.severity == "error"]
    waiting = [check for check in checks if check.status == "waiting"]
    status: Status = "failed" if failed else "waiting" if waiting else "built" if built else "reused"
    names = ", ".join(f"{check.index}:{check.type}" for check in failed)
    return result.model_copy(
        update={
            "status": status,
            "rows": manifest.rows,
            "duration": time.monotonic() - started,
            "peak_memory": manifest.peak_memory if built else None,
            "checks": checks,
            "error": f"checks failed: {names}; pointer not moved" if failed else "",
        }
    )


def plan_run(
    workspace: Workspace,
    plan: Plan,
    *,
    publish: Callable[[str, str], None],
    report: Callable[[NodeResult], None] = lambda result: None,
    approved: frozenset[str] = frozenset(),
    commit: str = "",
) -> list[NodeResult]:
    """The local executor: every step in dependency order, in this process."""
    results: dict[str, NodeResult] = {}
    good = {"built", "reused", "kept", "inlined"}
    for step in plan.steps:
        if step.action in ("inline", "keep"):
            status: Status = "inlined" if step.action == "inline" else "kept"
            result = NodeResult(node=step.node, status=status, fingerprint=step.fingerprint, reason=step.reason)
        elif any(results[need].status not in good for need in step.needs):
            result = NodeResult(node=step.node, status="skipped", reason="upstream failed")
        elif step.settled:
            result = NodeResult(node=step.node, status="reused", fingerprint=step.fingerprint, reason=step.reason)
        else:
            result = step_run(workspace, step, commit=commit, approved=step.node in approved)
            if result.status in good:
                publish(step.node, step.fingerprint)
                workspace.current[step.node] = step.fingerprint
        results[step.node] = result
        report(result)
    return list(results.values())
