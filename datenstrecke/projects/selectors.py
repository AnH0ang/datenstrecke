from dataclasses import dataclass, field

from django.shortcuts import get_object_or_404

from datenstrecke.engine.loading import project_load
from datenstrecke.engine.project import Project as Definition
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, MergeRequest, Project, branch_of


@dataclass(frozen=True)
class FileChange:
    path: str
    status: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class NodeChange:
    node: str
    role: str
    """`dataset` or `transform`."""
    flow: str
    type: str
    """The type of a transform, or the kind of a dataset."""
    status: str


@dataclass(frozen=True)
class Change:
    """What a branch brings to `main`."""

    branch: str
    base: str
    head: str
    ahead: int
    behind: int
    files: list[FileChange] = field(default_factory=list)
    nodes: list[NodeChange] = field(default_factory=list)
    conflicts: dict[str, str] = field(default_factory=dict)
    request: MergeRequest | None = None


def project_get(*, slug: str) -> Project:
    return get_object_or_404(Project, slug=slug)


def environment_commit(*, project: Project, environment: str) -> str:
    return repositories.commit_get(project.slug, branch_of(environment)).id


def definition_get(*, project: Project, ref: str) -> Definition:
    """The parsed project at a branch or commit. Parsing runs no project code."""
    return project_load(repositories.files_read(project.slug, ref))


def node_changes(*, before: Definition, after: Definition) -> list[NodeChange]:
    """The datasets and transforms that differ between two versions of a project."""
    found = []
    for name in sorted({*before.needs, *before.entries, *after.needs, *after.entries}):
        old, new = node_shape(definition=before, name=name), node_shape(definition=after, name=name)
        if old != new:
            side, status = (after, "changed" if old else "added") if new else (before, "removed")
            role, kind = node_role(definition=side, name=name)
            found.append(NodeChange(name, role, side.file_of(name), kind, status))
    return found


def node_shape(*, definition: Definition, name: str) -> tuple[object, ...] | None:
    """Everything that makes a node what it is. None when there is none, also not a broken one."""
    if name not in definition.needs and name not in definition.entries:
        return None
    return definition.transforms.get(name), definition.datasets.get(name), definition.file_of(name)


def node_role(*, definition: Definition, name: str) -> tuple[str, str]:
    """The role of a node, and its type or kind. A broken transform has no type."""
    entry = definition.entries.get(name)
    if entry and entry.section == "transforms":
        return "transform", definition.type_of(name) if name in definition.transforms else ""
    return "dataset", definition.kinds.get(name, "table")


def change_get(*, project: Project, branch: str) -> Change:
    slug = project.slug
    base, head = repositories.merge_base(slug, MAIN, branch), repositories.commit_get(slug, branch).id
    current = next(item for item in repositories.branch_list(slug) if item.name == branch)
    old, new = repositories.files_read(slug, base), repositories.files_read(slug, head)
    files = [
        FileChange(
            path=path,
            status="added" if path not in old else "removed" if path not in new else "changed",
            before=old.get(path),
            after=new.get(path),
        )
        for path in sorted(old.keys() | new.keys())
        if old.get(path) != new.get(path)
    ]
    return Change(
        branch=branch,
        base=base,
        head=head,
        ahead=current.ahead,
        behind=current.behind,
        files=files,
        nodes=node_changes(before=project_load(old), after=project_load(new)),
        conflicts=repositories.merge_preview(slug, source=MAIN, target=branch) if current.behind else {},
        request=MergeRequest.objects.filter(project=project, branch=branch, status="open")
        .select_related("author")
        .first(),
    )
