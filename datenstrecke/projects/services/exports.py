"""Everything of a project in one file, for whoever moves somewhere else or keeps a copy."""

import json
import tempfile
from collections.abc import Iterator
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any
from zipfile import ZIP_DEFLATED, ZIP_STORED

import structlog
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext_noop as _
from zipstream import ZipStream

from datenstrecke.access.selectors.audit import audit_list
from datenstrecke.access.selectors.bindings import binding_list
from datenstrecke.connections.selectors import connections_described
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.mlflow import model_download
from datenstrecke.integrations.store import store_open
from datenstrecke.organizations.models import UsageRecord
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.runs.models import Approval, CheckResult, NodeExecution, Pointer, Run, Snapshot
from datenstrecke.runs.selectors.exports import file_chunks
from datenstrecke.snapshots.manifest import Manifest

logger = structlog.get_logger(__name__)

PLACES = BoundedSemaphore(2)
"""An export holds a thread of the API until it is downloaded, and the Studio needs those."""

README = """\
Everything of the project {project}, exported from datenstrecke on {day}.

repository.git   All branches with their history. `git clone repository.git {project}` makes a folder to work in.
data/            Uploaded files, and the folders of connections on the server.
snapshots/       What each environment holds now: a Parquet file for each table, by environment and dataset.
models/          The models that each environment uses now, in the format of MLflow.
project.json     Settings, members, connections and notification channels. Secrets are left out.
*.jsonl          Runs, steps, check results, approvals, usage and the audit log, one JSON object on each line.
{missing}"""


def project_export(*, project: Project) -> Iterator[bytes]:
    """A ZIP file in pieces. Nothing of it is ever whole in the memory or on the disk, except for the models."""
    if not PLACES.acquire(blocking=False):
        raise ApplicationError(_("Other projects are being exported. Try again in a few minutes"), code="busy")

    def pieces() -> Iterator[bytes]:
        try:
            with tempfile.TemporaryDirectory(prefix="datenstrecke-export-") as folder:
                yield from archive_make(project=project, folder=Path(folder))
        finally:
            PLACES.release()

    logger.info("project exported", project=project.slug)
    return pieces()


def archive_make(*, project: Project, folder: Path) -> Iterator[bytes]:
    archive = ZipStream(compress_type=ZIP_DEFLATED)
    tree_add(archive=archive, root=repositories.repository_path(project.folder), name="repository.git")
    tree_add(archive=archive, root=project.data_folder, name="data")
    missing = snapshots_add(archive=archive, project=project, folder=folder)
    archive.add(json_of(project_describe_all(project=project), indent=2), "project.json")
    for name, rows in records_of(project=project).items():
        archive.add(lines_of(rows), f"{name}.jsonl")
    note = "".join(f"\nMissing: {item}" for item in missing)
    archive.add(README.format(project=project.slug, day=timezone.localdate(), missing=note), "README.txt")
    yield from archive


def tree_add(*, archive: ZipStream, root: Path, name: str) -> None:
    """The files of a folder. A link is left out, because it could lead to what belongs to somebody else."""
    for file in sorted(root.rglob("*")):
        if file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(root.resolve()):
            archive.add_path(str(file), f"{name}/{file.relative_to(root).as_posix()}")


def snapshots_add(*, archive: ZipStream, project: Project, folder: Path) -> list[str]:
    """What every environment points at. Returns what could not be read, because the rest is still worth having."""
    store, missing = store_open(project.folder), []
    for pointer in Pointer.objects.filter(project=project).select_related("snapshot").order_by("environment", "node"):
        place = f"{pointer.environment}/{pointer.node}"
        manifest = Manifest.model_validate(pointer.snapshot.manifest)
        archive.add(json_of(pointer.snapshot.manifest, indent=2), f"snapshots/{place}.json")
        if pointer.snapshot.kind == Snapshot.Kind.MODEL:
            target = folder / place
            if manifest.model and model_download(workspace=project.folder, uri=manifest.model.uri, folder=target):
                tree_add(archive=archive, root=target, name=f"models/{place}")
            else:
                missing.append(f"the model {place}")
        elif manifest.output:
            path = store.rows_path(manifest)
            if store.files.exists(path):
                chunks = file_chunks(store.files.open(path, "rb"))
                archive.add(chunks, f"snapshots/{place}.parquet", compress_type=ZIP_STORED)
            else:
                missing.append(f"the rows of {place}")
    return missing


def project_describe_all(*, project: Project) -> dict[str, Any]:
    return {
        "format": 1,
        "exported_at": timezone.now(),
        "project": project.slug,
        "description": project.description,
        "organization": project.organization.slug,
        "created_at": project.created_at,
        "remote_url": project.remote_url,
        "keep_snapshots": project.keep_snapshots,
        "keep_days": project.keep_days,
        "members": [
            {
                "kind": item.kind,
                "name": item.name,
                "email": item.email,
                "role": item.role.name,
                "environments": item.environments,
            }
            for item in binding_list(project=project)
        ],
        "connections": connections_described(project=project),
        "channels": [*project.channels.order_by("name").values("name", "kind", "target")],
        "language_models": [*project.language_models.order_by("name").values("name", "type", "config", "sees_rows")],
    }


def records_of(*, project: Project) -> dict[str, QuerySet[Any, dict[str, Any]]]:
    return {
        "runs": Run.objects.filter(project=project).order_by("created_at").values(
            "id", "environment", "commit", "targets", "params", "run_date", "status", "error", "trigger", "created_at",
            "started_at", "finished_at", "created_by__email",
        ),
        "steps": NodeExecution.objects.filter(run__project=project).order_by("run__created_at", "position").values(
            "run", "node", "type", "outputs", "action", "reason", "status", "attempts", "rows", "peak_memory", "error",
            "started_at", "finished_at",
        ),
        "checks": CheckResult.objects.filter(project=project).order_by("created_at").values(
            "run", "environment", "node", "type", "label", "severity", "status", "detail", "value", "created_at"
        ),
        "approvals": Approval.objects.filter(run__project=project).order_by("created_at").values(
            "run", "node", "status", "comment", "decided_by__email", "decided_at"
        ),
        "usage": UsageRecord.objects.filter(project=project.slug, organization=project.organization)
        .order_by("id")
        .values("created_at", "kind", "detail", "seconds", "memory", "amount"),
        "audit": audit_list(project=project.slug).order_by("id").values(
            "created_at", "principal", "token", "operation", "scope", "environment", "target", "outcome"
        ),
    }  # fmt: skip


def json_of(value: Any, **options: Any) -> bytes:
    return json.dumps(value, cls=DjangoJSONEncoder, ensure_ascii=False, **options).encode()


def lines_of(rows: QuerySet[Any, dict[str, Any]]) -> Iterator[bytes]:
    for row in rows.iterator(chunk_size=500):
        yield json_of(row) + b"\n"
