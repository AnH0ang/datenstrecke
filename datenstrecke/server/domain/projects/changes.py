"""How a branch differs from `main`."""

from datenstrecke.engine.project import Project as Definition
from datenstrecke.server.db.models import MAIN
from datenstrecke.server.domain.projects.definitions import definition_at
from datenstrecke.server.domain.projects.schemas import Change, FileChange, NodeChange, Role
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError


def node_changes(before: Definition, after: Definition) -> list[NodeChange]:
    """The datasets and transforms that differ between two versions of a project."""
    found = []
    for name in sorted({*before.needs, *before.entries, *after.needs, *after.entries}):
        old, new = node_shape(before, name), node_shape(after, name)
        if old != new:
            side, status = (after, "changed" if old else "added") if new else (before, "removed")
            role, kind = node_role(side, name)
            found.append(NodeChange(name, role, side.file_of(name), kind, status))
    return found


def node_shape(definition: Definition, name: str) -> tuple[object, ...] | None:
    """Everything that makes a node what it is. None when there is none, also not a broken one."""
    if name not in definition.needs and name not in definition.entries:
        return None
    return definition.transforms.get(name), definition.datasets.get(name), definition.file_of(name)


def node_role(definition: Definition, name: str) -> tuple[Role, str]:
    """The role of a node, and its type or kind. A broken transform has no type."""
    entry = definition.entries.get(name)
    if entry and entry.section == "transforms":
        return "transform", definition.type_of(name) if name in definition.transforms else ""
    return "dataset", definition.kinds.get(name, "table")


def change_get(slug: str, branch: str) -> Change:
    """What a branch brings to `main`. Whoever calls it adds the merge request."""
    if not repositories.branch_exists(slug, branch):
        raise ApplicationError(f"No branch {branch}", code="unknown_ref")
    base, head = repositories.merge_base(slug, MAIN, branch), repositories.commit_get(slug, branch).id
    current = next(item for item in repositories.branch_list(slug) if item.name == branch)
    before, after = definition_at(slug, base), definition_at(slug, head)
    old, new = before.files, after.files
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
        nodes=node_changes(before, after),
        conflicts=repositories.merge_preview(slug, source=MAIN, target=branch) if current.behind else {},
        request=None,
    )
