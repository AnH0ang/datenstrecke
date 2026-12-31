"""What projects share with each other. The file on `main` of the project that owns a dataset decides."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache

from datenstrecke.flows.dataset import Dataset
from datenstrecke.flows.loading import project_load
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project

NAMED = re.compile(r"\bdataset['\"]?\s*:\s*['\"]?([a-z][a-z0-9_-]*/[a-z][a-z0-9_]*)")
"""A dataset of another project, in the text of a flow."""


@dataclass(frozen=True)
class Offer:
    """A dataset that other projects may read."""

    spec: Dataset
    behind: tuple[str, ...]
    """The datasets of other projects that it is made of, each as `PROJECT/DATASET`."""


@dataclass(frozen=True)
class Sharing:
    """What a project says about others in its files."""

    offers: Mapping[str, Offer] = field(default_factory=dict)
    reads: Mapping[str, str] = field(default_factory=dict)
    """Its own datasets that are one of another project, each with that one as `PROJECT/DATASET`."""

    @property
    def named(self) -> set[str]:
        """The projects that it lets read something, or that it reads from."""
        lists = [offer.spec.shared for offer in self.offers.values() if isinstance(offer.spec.shared, list)]
        return {name for names in lists for name in names} | {path.partition("/")[0] for path in self.reads.values()}


@lru_cache(maxsize=512)
def sharing_read(folder: str, commit: str) -> Sharing:
    """A commit never changes, so its files are parsed once."""
    definition = project_load(repositories.files_read(folder, commit))
    reads = {name: spec.dataset for name, spec in definition.datasets.items() if spec.dataset}
    offers = {}
    for name, spec in definition.datasets.items():
        if spec.shared:
            behind = [path for read, path in reads.items() if read == name or read in definition.ancestors(name)]
            offers[name] = Offer(spec, tuple(behind))
    return Sharing(offers, reads)


def sharing_get(slug: str) -> Sharing:
    """What counts, which is what stands on `main`."""
    project = Project.objects.filter(slug=slug).first()
    if project is None:
        return Sharing()
    return sharing_read(project.folder, repositories.commit_get(project.folder, MAIN).id)


def offers_find(*, project: Project, paths: Iterable[str]) -> dict[str, Offer]:
    """The datasets among these that their projects share with this one."""
    found = {}
    for path in paths:
        slug, _, name = path.partition("/")
        offer = sharing_get(slug).offers.get(name)
        if offer and slug != project.slug and offer.spec.shared_with(project.slug):
            found[path] = offer
    return found


def key_awaited(slug: str) -> bool:
    """Whether a project says something about a key that maybe nobody has. Whoever takes it is trusted with that."""
    return any(slug in sharing_get(other).named for other in Project.objects.values_list("slug", flat=True))


def projects_missing(*, project: Project) -> list[str]:
    """The keys that a project names on `main` and that no project has."""
    named = sharing_get(project.slug).named
    return sorted(named - {*Project.objects.filter(slug__in=named).values_list("slug", flat=True)})


def shared_paths(*, project: Project, commit: str, overrides: Mapping[str, str]) -> set[str]:
    """The datasets of other projects that a version of a project names, with the edits that are not saved yet."""
    unsaved = {path for text in overrides.values() for path in NAMED.findall(text)}
    known = sharing_read(project.folder, repositories.commit_get(project.folder, commit).id)
    return {*known.reads.values(), *unsaved}
