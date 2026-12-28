"""Runs the checks of a dataset against a snapshot, all in one aggregation."""

from collections.abc import Iterable
from typing import Any

import polars as pl

from datenstrecke.engine.checks import BaseCheck, CheckResult, Subject
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.workspace import Workspace


def checks_keyed(workspace: Workspace, dataset: str) -> dict[str, BaseCheck]:
    """The checks of a dataset by the key of their result, which changes with the snapshot they compare with."""
    found, checks = {}, workspace.project.datasets[dataset].checks
    absent = references_absent(workspace, checks)
    for check in checks:
        # `previous` has no fingerprint in the pointers: such a check is judged once, when the snapshot is new.
        reference = check.reference() or ""
        # What could not be judged is judged again as soon as there are rows to compare with.
        salt = workspace.current.get(reference, "") + absent.get(reference, "")
        found[check.key(workspace.context, salt)] = check
    return found


def checks_open(workspace: Workspace, manifest: Manifest) -> list[BaseCheck]:
    """The checks that still stand between a snapshot and its pointer."""
    known = workspace.store.checks_get(manifest.node, manifest.fingerprint)
    return [
        check
        for key, check in checks_keyed(workspace, manifest.node).items()
        if key not in known or known[key].status == "waiting" or known[key].blocks
    ]


def checks_run(workspace: Workspace, manifest: Manifest, *, approved: bool = False) -> list[CheckResult]:
    """Results for every check of the dataset. Known results are kept, new checks run on the full snapshot."""
    dataset, store = manifest.node, workspace.store
    keyed = checks_keyed(workspace, dataset)
    if not keyed:
        return []
    before = store.checks_get(dataset, manifest.fingerprint)
    known = {key: result for key, result in before.items() if result.status != "waiting"}
    fresh = {key: check for key, check in keyed.items() if key not in known}
    subject = subject_of(workspace, manifest, fresh.values(), approved=approved)
    values = aggregate(subject.frame, fresh, workspace.context)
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
                severity="warn" if check.severity == "warn" else verdict.severity,
                status=verdict.status,
                detail=verdict.detail,
                value=verdict.value,
                bounds=verdict.bounds,
                about=check.about(),
                columns=verdict.columns,
            )
        )
    store.checks_put(dataset, manifest.fingerprint, results)
    return results


def subject_of(
    workspace: Workspace, manifest: Manifest, checks: Iterable[BaseCheck], *, approved: bool = False
) -> Subject:
    """What some checks of a dataset need to judge a snapshot."""
    dataset, store, checks = manifest.node, workspace.store, list(checks)
    current = workspace.snapshot(dataset)
    builds = max((check.learns() for check in checks), default=0)
    return Subject(
        frame=store.scan(manifest) if manifest.output else pl.LazyFrame(),
        context=workspace.context,
        metrics=manifest.metrics,
        current_metrics=current.metrics if current and current.fingerprint != manifest.fingerprint else {},
        references=reference_frames(workspace, dataset, checks),
        absent=references_absent(workspace, checks),
        history=store.history_get(workspace.context.environment, manifest, builds) if builds else [],
        approved=approved,
    )


def reference_frames(workspace: Workspace, dataset: str, checks: Iterable[BaseCheck]) -> dict[str, pl.LazyFrame]:
    """The data that checks compare with: the rows a model learned from, a table, or the snapshot before."""
    found = {}
    for reference in filter(None, {check.reference() for check in checks}):
        manifest = workspace.snapshot(dataset if reference == "previous" else reference)
        if manifest and manifest.model:
            trained, _, fingerprint = manifest.model.trained_on.partition("@")
            manifest = workspace.store.manifest_get(trained, fingerprint)
        if manifest and manifest.output:
            found[reference] = workspace.store.scan(manifest)
    return found


def references_absent(workspace: Workspace, checks: Iterable[BaseCheck]) -> dict[str, str]:
    """The references that will not have any rows either in the next build, each with the reason."""
    names = {check.reference() for check in checks} & workspace.project.datasets.keys()
    found = {name: reference_absent(workspace, name) for name in names if name}
    return {name: reason for name, reason in found.items() if reason}


def reference_absent(workspace: Workspace, name: str) -> str:
    project, manifest = workspace.project, workspace.snapshot(name)
    if manifest and manifest.model:
        return training_absent(workspace, manifest)
    # A model or a table that was never built may still come.
    kept = project.kinds[name] != "table" or project.stored(name)
    return "" if kept else f"{name} keeps no snapshot to compare with"


def training_absent(workspace: Workspace, model: Manifest) -> str:
    """Why the rows that a version learned from are not there. Empty when they are."""
    rows, _, fingerprint = model.model.trained_on.partition("@") if model.model else ("", "", "")
    if not rows:
        return f"{model.node} does not say which rows it learned from"
    if workspace.store.manifest_get(rows, fingerprint):
        return ""
    if rows in workspace.project.datasets and not workspace.project.stored(rows):
        return f"{model.node} learned from {rows}, which keeps no snapshot to compare with"
    return f"The rows that {model.node} learned from are not there any more. Train it again"


def aggregate(frame: pl.LazyFrame, checks: dict[str, BaseCheck], context: Context) -> dict[str, dict[str, Any]]:
    """What each check needs to know, by its key."""
    rules = [f'({rule}) AS "__{key}"' for key, check in checks.items() if (rule := check.rule(context))]
    if rules:
        frame = frame.sql(f"SELECT *, {', '.join(rules)} FROM self")
    wanted = {key: check.aggregate(f"__{key}") for key, check in checks.items()}
    exprs = [
        pl.struct(expr.alias(name) for name, expr in values.items()).alias(key)
        for key, values in wanted.items()
        if values
    ]
    return frame.select(exprs).collect(engine="streaming").row(0, named=True) if exprs else {}
