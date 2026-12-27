"""Runs the checks of a dataset against a snapshot, all in one aggregation."""

from typing import Any

import polars as pl

from datenstrecke.engine.checks import BaseCheck, CheckResult, Subject
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.sql import self_run
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.workspace import Workspace


def checks_keyed(workspace: Workspace, dataset: str) -> dict[str, BaseCheck]:
    """The checks of a dataset by the key of their result, which changes with the snapshot they compare with."""
    # `previous` has no fingerprint in the pointers: such a check is judged once, when the snapshot is new.
    return {
        check.key(workspace.context, workspace.current.get(check.reference() or "", "")): check
        for check in workspace.project.datasets[dataset].checks
    }


def checks_open(workspace: Workspace, manifest: Manifest) -> int:
    """How many checks still stand between a snapshot and its pointer."""
    known = workspace.store.checks_get(manifest.node, manifest.fingerprint)
    return sum(
        key not in known
        or known[key].status == "waiting"
        or (known[key].status == "failed" and check.severity == "error")
        for key, check in checks_keyed(workspace, manifest.node).items()
    )


def checks_run(workspace: Workspace, manifest: Manifest, *, approved: bool = False) -> list[CheckResult]:
    """Results for every check of the dataset. Known results are kept, new checks run on the full snapshot."""
    dataset, store = manifest.node, workspace.store
    keyed = checks_keyed(workspace, dataset)
    if not keyed:
        return []
    before = store.checks_get(dataset, manifest.fingerprint)
    known = {key: result for key, result in before.items() if result.status != "waiting"}
    fresh = {key: check for key, check in keyed.items() if key not in known}
    frame = store.scan(manifest) if manifest.output else pl.LazyFrame()
    values = aggregate(frame, fresh, workspace.context)
    current = workspace.snapshot(dataset)
    subject = Subject(
        frame=frame,
        context=workspace.context,
        metrics=manifest.metrics,
        current_metrics=current.metrics if current and current.fingerprint != manifest.fingerprint else {},
        references=reference_frames(workspace, dataset, fresh),
        approved=approved,
    )
    results = []
    for key, check in keyed.items():
        verdict = known[key] if key in known else check.verdict(values.get(key, {}), subject)
        results.append(
            CheckResult(
                node=dataset,
                key=key,
                index=workspace.project.datasets[dataset].checks.index(check),
                type=check.tag(),
                label=check.label(),
                severity=check.severity,
                status=verdict.status,
                detail=verdict.detail,
                value=verdict.value,
            )
        )
    store.checks_put(dataset, manifest.fingerprint, results)
    return results


def reference_frames(workspace: Workspace, dataset: str, checks: dict[str, BaseCheck]) -> dict[str, pl.LazyFrame]:
    """The data that drift checks compare with: the rows a model learned from, a table, or the snapshot before."""
    found = {}
    for reference in filter(None, {check.reference() for check in checks.values()}):
        manifest = workspace.snapshot(dataset if reference == "previous" else reference)
        if manifest and manifest.model:
            trained, _, fingerprint = manifest.model.trained_on.partition("@")
            manifest = workspace.store.manifest_get(trained, fingerprint)
        if manifest and manifest.output:
            found[reference] = workspace.store.scan(manifest)
    return found


def aggregate(frame: pl.LazyFrame, checks: dict[str, BaseCheck], context: Context) -> dict[str, dict[str, Any]]:
    """What each check needs to know, by its key."""
    rules = [f'({rule}) AS "__{key}"' for key, check in checks.items() if (rule := check.rule(context))]
    if rules:
        frame = self_run(frame, f"SELECT *, {', '.join(rules)} FROM self")
    wanted = {key: check.aggregate(f"__{key}") for key, check in checks.items()}
    exprs = [
        pl.struct(expr.alias(name) for name, expr in values.items()).alias(key)
        for key, values in wanted.items()
        if values
    ]
    return frame.select(exprs).collect(engine="streaming").row(0, named=True) if exprs else {}
