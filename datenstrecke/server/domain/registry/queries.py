"""The versions of a model, and what was measured about them."""

from typing import Any

import msgspec
from sqlalchemy import Text, cast, select
from sqlalchemy.orm import joinedload, undefer

from datenstrecke.engine.learning.metrics import MINIMIZED, metrics_sort
from datenstrecke.server.db import models as m
from datenstrecke.server.db.models.snapshot import SnapshotKind
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.registry import schemas as s
from datenstrecke.server.domain.runs.schemas import CheckResult, Snapshot
from datenstrecke.server.lib.exceptions import NotFoundError


async def snapshot_find(
    session: Session, project: m.Project, node: str, fingerprint: str, kind: SnapshotKind
) -> m.Snapshot:
    """A model or an evaluation with its whole manifest."""
    found = await session.scalar(
        select(m.Snapshot)
        .where(
            m.Snapshot.project_id == project.id,
            m.Snapshot.node == node,
            m.Snapshot.kind == kind,
            m.Snapshot.fingerprint == fingerprint,
        )
        .options(undefer(m.Snapshot.manifest))
    )
    if found is None:
        raise NotFoundError
    return found


async def report_read(session: Session, project: m.Project, node: str, fingerprint: str) -> s.EvaluationReport:
    """An evaluation. Its report goes from the database to the browser as text, because it can have megabytes."""
    row: Any = (
        await session.execute(
            select(m.Snapshot, cast(m.Snapshot.manifest["report"], Text)).where(
                m.Snapshot.project_id == project.id,
                m.Snapshot.node == node,
                m.Snapshot.kind == "evaluation",
                m.Snapshot.fingerprint == fingerprint,
            )
        )
    ).first()
    if row is None:
        raise NotFoundError
    snapshot, report = row
    raw: Any = msgspec.Raw(report.encode() if report else b"null")
    return s.EvaluationReport(node, fingerprint, snapshot.built_at, snapshot.metrics, raw)


async def evaluations_read(session: Session, project: m.Project) -> dict[str, list[s.Evaluation]]:
    """Version to what was measured about it, newest first."""
    rows = await session.execute(
        select(m.Snapshot.node, m.Snapshot.fingerprint, m.Snapshot.built_at, m.Snapshot.summary)
        .where(
            m.Snapshot.project_id == project.id,
            m.Snapshot.kind == "evaluation",
        )
        .order_by(m.Snapshot.built_at.desc())
    )
    found: dict[str, list[s.Evaluation]] = {}
    for node, own, built_at, summary in rows:
        metrics, minimized = summary["metrics"], summary["minimized"]
        # An evaluation from before this was recorded has the usual metrics only.
        less = [name for name in metrics if name in MINIMIZED] if minimized is None else minimized
        for fingerprint in summary["inputs"].values():
            entry = s.Evaluation(node, own, built_at, metrics_sort(metrics), less)
            found.setdefault(fingerprint, []).append(entry)
    return found


async def checks_of(session: Session, project: m.Project, node: str) -> dict[str, list[CheckResult]]:
    """Version to the last result of each of its checks."""
    table = m.CheckResult.__table__
    rows = await session.execute(
        select(table)
        .where(table.c.project_id == project.id, table.c.node == node)
        .distinct(table.c.fingerprint, table.c.key)
        .order_by(table.c.fingerprint, table.c.key, table.c.created_at.desc())
    )
    found: dict[str, list[CheckResult]] = {}
    for result in msgspec.convert(rows.all(), list[CheckResult], from_attributes=True):
        found.setdefault(result.fingerprint, []).append(result)
    return {fingerprint: sorted(checks, key=lambda check: check.index) for fingerprint, checks in found.items()}


async def versions_read(session: Session, project: m.Project, node: str) -> list[s.Version]:
    """Every version of a model, newest first."""
    snapshots = list(
        await session.scalars(
            select(m.Snapshot)
            .where(m.Snapshot.project_id == project.id, m.Snapshot.node == node, m.Snapshot.kind == "model")
            .options(undefer(m.Snapshot.manifest), joinedload(m.Snapshot.note))
            .order_by(m.Snapshot.built_at.desc())
        )
    )
    if not snapshots:
        return []
    pointers = await session.execute(
        select(m.Pointer.fingerprint, m.Pointer.environment).where(
            m.Pointer.project_id == project.id, m.Pointer.node == node
        )
    )
    used: dict[str, list[str]] = {}
    for fingerprint, environment in pointers:
        used.setdefault(fingerprint, []).append(environment)
    checks = await checks_of(session, project, node)
    measured = await evaluations_read(session, project)
    return [
        version_make(
            snapshot,
            environments=sorted(used.get(snapshot.fingerprint, []), key=lambda name: (name != m.PROD, name)),
            checks=checks.get(snapshot.fingerprint, []),
            evaluations=measured.get(snapshot.fingerprint, []),
        )
        for snapshot in snapshots
    ]


def version_make(snapshot: m.Snapshot, **values: Any) -> s.Version:
    """A version as its manifest tells it. An older one lacks what was not recorded yet."""
    model, report = snapshot.manifest["model"], snapshot.manifest.get("report") or {}
    recipe, note = model.get("recipe"), snapshot.note
    own = {model["metric"]} if model.get("minimize") else set()
    return msgspec.convert(
        {
            "version": model["version"],
            "run_id": model["run_id"],
            "task": model["task"],
            "target": model["target"],
            "features": model["features"],
            "inputs": model.get("inputs")
            or [{"name": name, "type": kind} for name, kind in model.get("schema_", {}).items()],
            "classes": [str(name) for name in model.get("classes", [])],
            "params": model["params"],
            "trained_on": model["trained_on"],
            "metrics": snapshot.metrics,
            "importance": report.get("importance", []),
            "estimators": [member["estimator"] for member in recipe["members"]] if recipe else [],
            "minimized": [name for name in snapshot.metrics if name in MINIMIZED | own],
            "learning": report.get("learning", []),
            "trees": report.get("trees", 0),
            "warnings": report.get("warnings", []),
            "note": note.text if note else "",
            "tags": note.tags if note else [],
            "lock": model.get("lock", ""),
            "snapshot": Snapshot.of(snapshot),
            **values,
        },
        s.Version,
        strict=False,
    )


async def card_find(session: Session, project: m.Project, node: str) -> s.ModelCard:
    """An empty card for a model that nobody has described yet."""
    found = await session.scalar(
        select(m.ModelCard)
        .where(m.ModelCard.project_id == project.id, m.ModelCard.node == node)
        .options(joinedload(m.ModelCard.edited_by))
    )
    return s.ModelCard.of(found) if found else s.ModelCard("", "", "", "", None)
