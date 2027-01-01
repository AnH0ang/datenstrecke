"""Whether the database and the files of an installation fit together, as they have to after a restore."""

from collections.abc import Iterator

import pygit2

from datenstrecke.connections.models import Binding, SharedBinding
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.runs.models import Pointer
from datenstrecke.snapshots.manifest import Manifest

ENCRYPTED = "gAAAA"
"""How everything starts that Fernet has encrypted."""


def installation_verify() -> Iterator[str]:
    """What is missing, one line for each. Nothing means that every project can go on where it was."""
    for project in Project.objects.order_by("slug"):
        try:
            repositories.commit_get(project.folder, MAIN)
        except pygit2.GitError as error:
            yield f"{project.slug}: the repository can't be opened: {error}"
            continue
        yield from snapshots_verify(project=project)
    for model in (Binding, SharedBinding):
        for binding in model.objects.select_related("connection"):
            # A secret that the key can't open comes back as it is stored.
            if ENCRYPTED in str(binding.secrets):
                yield f"The secrets of the connection {binding.connection.name} belong to another DJANGO_SECRET_KEY"


def snapshots_verify(*, project: Project) -> Iterator[str]:
    store = store_open(project.folder)
    for pointer in Pointer.objects.filter(project=project).select_related("snapshot"):
        place = f"{project.slug}: {pointer.node} in {pointer.environment}"
        manifest = Manifest.model_validate(pointer.snapshot.manifest)
        if store.manifest_get(pointer.node, pointer.fingerprint) is None:
            yield f"{place} has no snapshot"
        elif manifest.output and not store.files.exists(store.rows_path(manifest)):
            yield f"{place} has lost its rows"
