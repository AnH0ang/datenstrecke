"""Datasets that a project shares with others: who reads them, and which snapshot they get.

Whoever may not read one learns nothing, also not whether there is such a project.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db.models import Q

from datenstrecke.catalog.selectors.meant import snapshot_meant
from datenstrecke.catalog.selectors.offers import offers_find, sharing_get
from datenstrecke.connections.types.shared import SharedSnapshot
from datenstrecke.flows.dataset import Dataset
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import PROD, Project
from datenstrecke.runs.models import Pointer, Snapshot
from datenstrecke.snapshots.store import Manifest


def shared_snapshots(*, project: Project, paths: Iterable[str]) -> dict[str, Snapshot]:
    """The snapshots that others have in `prod` of what they share with a project."""
    return snapshots_current(reader=project.slug, paths=[*offers_find(project=project, paths=paths)])


def snapshots_current(*, reader: str, paths: list[str]) -> dict[str, Snapshot]:
    if not paths:
        return {}
    wanted = Q()
    for path in paths:
        slug, _, name = path.partition("/")
        wanted |= Q(project__slug=slug, node=name)
    pointers = Pointer.objects.filter(wanted, environment=PROD).select_related(
        "snapshot__run", "snapshot__project", "project"
    )
    found = {f"{pointer.project.slug}/{pointer.node}": pointer.snapshot for pointer in pointers}
    return {path: snapshot for path, snapshot in found.items() if snapshot_meant(snapshot, path=path, reader=reader)}


def shared_resolve(
    *, project: Project, paths: Iterable[str], pinned: Mapping[str, str] | None = None
) -> dict[str, dict[str, Any]]:
    """What the engine has to know about datasets of other projects. One that is not shared is left out.

    `pinned` are the fingerprints of a plan, so that every step of a run reads the same snapshots, whatever is built
    meanwhile.
    """
    offers = offers_find(project=project, paths=paths)
    if pinned is None:
        snapshots = snapshots_current(reader=project.slug, paths=[*offers])
    else:
        snapshots = snapshots_pinned(reader=project.slug, paths=[*offers], pinned=pinned)
    found = {}
    for path, offer in offers.items():
        snapshot = snapshots.get(path)
        found[path] = SharedSnapshot(
            fingerprint=snapshot.fingerprint if snapshot else "",
            file=rows_location(snapshot=snapshot) if snapshot else "",
            comes_from=datasets_behind(project=project, path=path),
            notice=notice_of(path=path, spec=offer.spec),
        ).model_dump()
    return found


def snapshots_pinned(*, reader: str, paths: list[str], pinned: Mapping[str, str]) -> dict[str, Snapshot]:
    found = {}
    for path in paths:
        slug, _, name = path.partition("/")
        asked = Snapshot.objects.filter(project__slug=slug, node=name, fingerprint=pinned.get(path, ""))
        snapshot = asked.select_related("run", "project").first()
        if snapshot and snapshot_meant(snapshot, path=path, reader=reader):
            found[path] = snapshot
    return found


def rows_location(*, snapshot: Snapshot) -> str:
    store = store_open(snapshot.project.folder)
    return store.location(store.rows_path(Manifest.model_validate(snapshot.manifest)))


def notice_of(*, path: str, spec: Dataset) -> str:
    if spec.trust != "deprecated":
        return ""
    slug = path.partition("/")[0]
    return f"{path} is deprecated{f'. Use {slug}/{spec.instead} instead' if spec.instead else ''}"


def datasets_behind(*, project: Project, path: str) -> list[str]:
    """The datasets of a project that one of another project is made of, maybe through further projects."""
    found, seen, pending = set(), set(), [path]
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        slug, _, name = current.partition("/")
        if slug == project.slug:
            found.add(name)
        elif offer := sharing_get(slug).offers.get(name):
            pending += offer.behind
    return sorted(found)


@dataclass(frozen=True)
class SharedDataset:
    """A dataset that a project may read from another one."""

    project: str
    dataset: str
    spec: Dataset
    snapshot: Snapshot | None

    @property
    def built_at(self) -> datetime | None:
        return self.snapshot.built_at if self.snapshot else None

    @property
    def rows(self) -> int | None:
        return self.snapshot.rows if self.snapshot else None

    @property
    def columns(self) -> list[dict[str, str]]:
        given = self.snapshot.columns if self.snapshot else []
        about = self.spec.columns
        return [{"name": item.name, "type": item.type, "description": about.get(item.name, "")} for item in given]


def shared_list(*, project: Project) -> list[SharedDataset]:
    """Everything that other projects share with this one."""
    offers = {}
    for slug in Project.objects.exclude(id=project.id).order_by("slug").values_list("slug", flat=True):
        for name, offer in sharing_get(slug).offers.items():
            if offer.spec.shared_with(project.slug):
                offers[f"{slug}/{name}"] = offer
    snapshots = snapshots_current(reader=project.slug, paths=[*offers])
    return [
        SharedDataset(*path.split("/"), spec=offer.spec, snapshot=snapshots.get(path)) for path, offer in offers.items()
    ]


@dataclass(frozen=True)
class Reader:
    """A project that reads a shared dataset on its `main`."""

    dataset: str
    """What is read."""
    project: str
    name: str
    """What it is called there."""


def reader_list(*, project: Project) -> list[Reader]:
    """Who reads the shared datasets of a project. One that names a dataset without the right to is none."""
    offers = sharing_get(project.slug).offers
    if not offers:
        return []
    found = []
    for slug in Project.objects.exclude(id=project.id).order_by("slug").values_list("slug", flat=True):
        for name, path in sharing_get(slug).reads.items():
            owner, _, dataset = path.partition("/")
            if owner == project.slug and dataset in offers and offers[dataset].spec.shared_with(slug):
                found.append(Reader(dataset, slug, name))
    return sorted(found, key=lambda reader: (reader.dataset, reader.project, reader.name))
