from dataclasses import dataclass, field

from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.loading import project_load
from datenstrecke.flows.project import Project as Definition
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, MergeRequest, Project
from datenstrecke.projects.selectors.remotes import RemoteSide, remote_side_get
from datenstrecke.projects.selectors.reviews import BranchReview, branch_review_get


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
    review: BranchReview | None = None
    remote: RemoteSide | None = None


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
    folder = project.folder
    if not repositories.branch_exists(folder, branch):
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    base, head = repositories.merge_base(folder, MAIN, branch), repositories.commit_get(folder, branch).id
    current = next(item for item in repositories.branch_list(folder) if item.name == branch)
    old, new = repositories.files_read(folder, base), repositories.files_read(folder, head)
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
        conflicts=repositories.merge_preview(folder, source=MAIN, target=branch) if current.behind else {},
        request=MergeRequest.objects.filter(project=project, branch=branch, status=MergeRequest.Status.OPEN)
        .select_related("author")
        .first(),
        review=branch_review_get(project=project, branch=branch, commit=head),
        remote=remote_side_get(project=project, branch=branch),
    )
