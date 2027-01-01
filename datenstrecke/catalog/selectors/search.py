"""What all projects hold on `main`, to find it without knowing where it is."""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from django.db.models import Func, JSONField

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import project_list_granted
from datenstrecke.authentication.models import Token
from datenstrecke.catalog.selectors.offers import sharing_get
from datenstrecke.catalog.selectors.sharing import shared_snapshots
from datenstrecke.flows.loading import project_load
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.reports.loading import reports_load
from datenstrecke.runs.models import Pointer
from datenstrecke.users.models import User

KINDS = ["table", "evaluation", "model", "report", "flow", "column"]
"""The first three are datasets, by what they hold."""


@dataclass(frozen=True)
class Entry:
    """Something with a name that somebody may look for."""

    kind: str
    project: str
    name: str
    """Of a flow, its file."""
    flow: str
    """The file in which it stands."""
    description: str = ""
    dataset: str = ""
    """Of a column."""
    owner: str = ""
    tags: tuple[str, ...] = ()
    trust: str = ""
    source: str = ""
    """Of a dataset that another project shares: that one, as `PROJECT/DATASET`."""

    def rank(self, words: list[str]) -> int | None:
        """How well it fits, from 0 on. None when it does not have every word.

        `tag:money` looks only at the tags, and `owner:` and `trust:` work the same way.
        """
        fields = {"tag": " ".join(self.tags), "owner": self.owner, "trust": self.trust}
        own = " ".join([self.name, self.description, self.source, *fields.values()]).lower()
        name = self.name.lower()
        found = 0
        for word in words:
            field, _, value = word.partition(":")
            if field in fields and value:
                if value not in fields[field].lower():
                    return None
                found += 1
            elif word in own:
                found += 1
            elif word not in self.project:
                return None
        if not found:
            # Only the project has this name, and there is a list of projects already.
            return None
        text = " ".join(words)
        order = [name == text, name.startswith(text), all(word in name for word in words)]
        return order.index(True) if True in order else len(order)


@lru_cache(maxsize=512)
def catalog_get(slug: str, folder: str, commit: str) -> tuple[Entry, ...]:
    """The entries of a commit. A commit never changes, so its files are parsed once."""
    definition = project_load(repositories.files_read(folder, commit))
    entries = []
    for file, document in definition.documents.items():
        if file.startswith("flows/"):
            entries.append(Entry("flow", slug, file, file, str(document.get("description") or "")))
    for name, loaded in reports_load(definition).items():
        texts = [loaded.report.title, loaded.report.description] if loaded.report else []
        entries.append(Entry("report", slug, name, loaded.file, ": ".join(filter(None, texts))))
    for name, dataset in definition.datasets.items():
        labels = {"owner": dataset.owner, "tags": tuple(dataset.tags), "trust": dataset.trust or ""}
        flow = definition.file_of(name)
        source = dataset.dataset or ""
        entries.append(Entry(definition.kinds[name], slug, name, flow, dataset.description, source=source, **labels))
        entries += [Entry("column", slug, column, flow, about, name) for column, about in dataset.columns.items()]
    return tuple(entries)


def columns_built(*, user: User, token: Token | None) -> Iterator[tuple[str, str, list[str]]]:
    """The columns of what `prod` holds: project, dataset and names. Statistics stay in the database."""
    projects = project_list_granted(user=user, scope=Scope.DATASET_READ, environment=PROD, token=token)
    path = "jsonb_path_query_array(%(expressions)s, '$.output.columns[*].name')"
    names = Func("snapshot__manifest", template=path, output_field=JSONField())
    pointers = Pointer.objects.filter(project__in=projects, environment=PROD).annotate(names=names)
    yield from pointers.values_list("project__slug", "node", "names")
    for project in projects:
        if reads := sharing_get(project.slug).reads:
            shared = shared_snapshots(project=project, paths=reads.values())
            for name, path in reads.items():
                yield project.slug, name, [column.name for column in shared[path].columns] if path in shared else []


def catalog_list(*, user: User, token: Token | None = None) -> list[Entry]:
    """Everything on `main` of every project whose flows somebody may read."""
    projects: list[Project] = list(project_list_granted(user=user, scope=Scope.FLOW_READ, token=token))
    entries = [
        entry
        for project in projects
        for entry in catalog_get(project.slug, project.folder, repositories.commit_get(project.folder, MAIN).id)
    ]
    datasets = {(entry.project, entry.name): entry for entry in entries if entry.kind in ("table", "evaluation")}
    known = {(entry.project, entry.dataset, entry.name) for entry in entries if entry.kind == "column"}
    for slug, node, names in columns_built(user=user, token=token):
        if holder := datasets.get((slug, node)):
            new = [name for name in names if (slug, node, name) not in known]
            entries += [Entry("column", slug, name, holder.flow, dataset=node) for name in new]
    return entries


def catalog_search(*, user: User, text: str, limit: int, token: Token | None = None) -> list[Entry]:
    """The best entries of each kind for a text. All its words have to be there, in any order."""
    words = text.lower().split()
    ranked = [(entry.rank(words), entry) for entry in catalog_list(user=user, token=token)] if words else []
    found = [(rank, entry) for rank, entry in ranked if rank is not None]
    # What nobody should build on comes last.
    found.sort(key=lambda item: (item[0], item[1].trust == "deprecated", item[1].name, item[1].project))
    return [entry for kind in KINDS for entry in [entry for _, entry in found if entry.kind == kind][:limit]]
