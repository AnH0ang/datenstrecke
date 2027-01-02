"""Questions about a version that need the model itself. The interactive pool answers them."""

import io
import uuid
from pathlib import Path
from typing import Any

import polars as pl
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_noop as _

from datenstrecke.connections.types.looks.csv_look import csv_look
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.integrations.store import store_open, upload_path
from datenstrecke.projects.models import Project
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.selectors.exports import csv_chunks, flat, xlsx_chunks
from datenstrecke.runs.selectors.snapshots import pointers_get

LARGEST = 20 * 1024 * 1024
"""Bytes of a file that a model scores while somebody waits."""


def snapshot_ask(*, project: Project, environment: str, snapshot: Snapshot, type: str, **values: Any) -> dict[str, Any]:
    """`type` names a class in `registry/questions`, and `values` are its fields."""
    question = {"type": type, "node": snapshot.node, "fingerprint": snapshot.fingerprint, **values}
    return task_run(project=project, environment=environment, task="ask", question=question)


def counterfactuals_search(
    *,
    project: Project,
    environment: str,
    snapshot: Snapshot,
    outcome: str | None,
    min: float | None,
    max: float | None,
    **values: Any,
) -> dict[str, Any]:
    """The smallest changes of a row that lead to an outcome, or into a range."""
    if outcome is None and min is None and max is None:
        raise ApplicationError(_("Say what is wanted: an outcome, or min or max"), code="no_wish")
    return snapshot_ask(
        project=project,
        environment=environment,
        snapshot=snapshot,
        type="counterfactual",
        outcome=outcome,
        min=min,
        max=max,
        **values,
    )


def drift_measure(*, project: Project, environment: str, node: str, snapshot: Snapshot) -> dict[str, Any]:
    """A build of a dataset beside the rows that a model learned from."""
    version = snapshot.manifest["parts"]["inputs"].get(node) or pointers_get(
        project=project, environment=environment
    ).get(node)
    measured = Snapshot.objects.filter(
        project=project, kind=Snapshot.Kind.EVALUATION, manifest__contains={"parts": {"inputs": {node: version}}}
    )
    # Recorded predictions are what the drift is about, so they can't be the measure for it.
    measured = measured.exclude(manifest__contains={"report": {"recorded": True}})
    evaluation = measured.order_by("-built_at").values_list("node", "fingerprint").first() if version else None
    return snapshot_ask(
        project=project, environment=environment, snapshot=snapshot, type="drift", model=node, evaluation=evaluation
    )


def versions_compare(
    *, project: Project, environment: str, snapshot: Snapshot, versions: list[dict[str, str]]
) -> dict[str, Any]:
    """How good several models are on the rows of an evaluation."""
    for version in versions:
        model_version_get(project=project, **version)
    return snapshot_ask(project=project, environment=environment, snapshot=snapshot, type="compare", versions=versions)


def file_score(
    *, project: Project, environment: str, snapshot: Snapshot, file: UploadedFile, threshold: float | None
) -> tuple[str, bytes]:
    """The rows of a file with what a version says about them, as a file of the same type. Nothing of it is kept."""
    name = Path(file.name or "rows")
    ending = name.suffix.lower().removeprefix(".")
    if ending not in ("csv", "xlsx", "parquet"):
        raise ApplicationError(_("Upload a CSV, Excel (.xlsx) or Parquet file"), code="unknown_file_type")
    if (file.size or 0) > LARGEST:
        raise ApplicationError(
            _("The file is larger than {value} MB. Score it with a predict transform"),
            code="too_large",
            values={"value": LARGEST // 1024**2},
        )
    store, token = store_open(project.folder), uuid.uuid4().hex
    place, into = upload_path(store, f"{token}.{ending}"), upload_path(store, f"{token}-scored.parquet")
    try:
        sent = file.read()
        store.write(place, sent)
        snapshot_ask(
            project=project,
            environment=environment,
            snapshot=snapshot,
            type="score_file",
            file=place,
            ending=ending,
            into=into,
            threshold=threshold,
        )
        content = store.files.cat_file(into)
    finally:
        store.delete(place)
        store.delete(into)
    rows = flat(pl.scan_parquet(io.BytesIO(content)))
    if ending == "csv":
        # The answer is written as the file was, so that the same program opens it.
        sent_as = csv_look(sent).options
        content = (
            b"".join(csv_chunks(rows, decimal_comma=True))
            if sent_as.get("decimal_comma")
            else rows.collect().write_csv(separator=sent_as.get("separator", ",")).encode()
        )
    elif ending == "xlsx":
        content = b"".join(xlsx_chunks(frame=rows, name=snapshot.node))
    return f"{name.stem}-scored.{ending}", content
