"""Runs the checks of a node against a snapshot, all in one aggregation."""

from typing import Any

import polars as pl

from datenstrecke.engine.checks import CheckResult
from datenstrecke.engine.checks.approval import Approval
from datenstrecke.engine.checks.base import Check, Subject
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.project import Project
from datenstrecke.engine.store import Manifest, Store


def reference_salt(project: Project, check: Check, store: Store, current: dict[str, str]) -> str:
    """The snapshot a check compares with. `previous` is left out: it is judged once, when the snapshot is new."""
    reference = check.reference()
    if not reference or reference == "previous" or reference not in project.nodes:
        return ""
    return current.get(reference, "")


def checks_keyed(
    project: Project, name: str, context: Context, store: Store, current: dict[str, str]
) -> list[tuple[str, Check]]:
    keyed = []
    for check in project.nodes[name].checks:
        salt = reference_salt(project, check, store, current)
        if isinstance(check, Approval) and not check.required(context.environment):
            salt = context.environment
        keyed.append((check.key(context, salt), check))
    return keyed


def checks_pending(
    project: Project, manifest: Manifest, context: Context, store: Store, current: dict[str, str]
) -> int:
    """How many checks have no passing result for this snapshot yet."""
    keyed = checks_keyed(project, manifest.node, context, store, current)
    known = store.checks_get(manifest.node, manifest.fingerprint) if keyed else {}
    open_ = [key for key, check in keyed if key not in known or known[key].status == "waiting"]
    failed = [
        key for key, check in keyed if check.severity == "error" and key in known and known[key].status == "failed"
    ]
    return len(open_) + len(failed)


def reference_frames(
    project: Project, name: str, checks: list[Check], store: Store, current: dict[str, str]
) -> dict[str, pl.LazyFrame]:
    """The data that drift checks compare with: a model's training rows, or the snapshot before."""
    found: dict[str, pl.LazyFrame] = {}
    for reference in {check.reference() for check in checks} - {None}:
        source = name if reference == "previous" else str(reference)
        manifest = store.manifest_get(source, current[source]) if source in current else None
        output = ""
        if manifest and manifest.model:
            place, _, fingerprint = manifest.model.trained_on.partition("@")
            trained, _, output = place.partition(".")
            manifest = store.manifest_get(trained, fingerprint)
        if manifest and output in manifest.outputs:
            found[str(reference)] = store.scan(manifest, output)
    return found


def checks_run(
    *,
    project: Project,
    manifest: Manifest,
    context: Context,
    store: Store,
    current: dict[str, str],
    approved: bool = False,
) -> list[CheckResult]:
    """Results for every check of the node. Known results are kept, new checks run on the full snapshot."""
    name = manifest.node
    keyed = checks_keyed(project, name, context, store, current)
    if not keyed:
        return []
    known = {
        key: result
        for key, result in store.checks_get(name, manifest.fingerprint).items()
        if result.status != "waiting"
    }
    outputs = {output: store.scan(manifest, output) for output in manifest.outputs}
    frame = next(iter(outputs.values())) if outputs else pl.LazyFrame()
    if len(outputs) > 1:
        frame = pl.concat(list(outputs.values()))
    fresh = [(index, key, check) for index, (key, check) in enumerate(keyed) if key not in known]
    values = aggregate(frame, [(index, check) for index, _, check in fresh], context)
    before = store.manifest_get(name, current[name]) if name in current else None
    subject = Subject(
        frame=frame,
        schema=frame.collect_schema(),
        context=context,
        metrics=manifest.metrics,
        current_metrics=before.metrics if before and before.fingerprint != manifest.fingerprint else {},
        references=reference_frames(project, name, [check for _, _, check in fresh], store, current),
    )
    results = []
    for index, (key, check) in enumerate(keyed):
        if key in known:
            results.append(known[key].model_copy(update={"index": index, "severity": check.severity}))
            continue
        shared = {"key": key, "index": index, "type": check.tag(), "label": check.label(), "severity": check.severity}
        if isinstance(check, Approval) and check.required(context.environment):
            status, detail = ("passed", "approved") if approved else ("waiting", "waits for a person")
            results.append(CheckResult(**shared, status=status, detail=detail))
            continue
        verdict = check.verdict(values.get(index, {}), subject)
        status = "passed" if verdict.passed else "failed"
        results.append(CheckResult(**shared, status=status, detail=verdict.detail, value=verdict.value))
    store.checks_put(name, manifest.fingerprint, results)
    return results


def aggregate(frame: pl.LazyFrame, checks: list[tuple[int, Check]], context: Context) -> dict[int, dict[str, Any]]:
    rules = {f"__rule_{index}": check.computed(context) for index, check in checks}
    written = [f'({sql}) AS "{name}"' for name, sql in rules.items() if sql]
    if written:
        frame = frame.sql(f"SELECT *, {', '.join(written)} FROM self")
    wanted = [
        expression.alias(f"{index}|{name}")
        for index, check in checks
        for name, expression in check.aggregate(f"__rule_{index}").items()
    ]
    if not wanted:
        return {}
    found: dict[int, dict[str, Any]] = {}
    for key, value in frame.select(wanted).collect(engine="streaming").row(0, named=True).items():
        index, name = key.split("|", 1)
        found.setdefault(int(index), {})[name] = value
    return found
