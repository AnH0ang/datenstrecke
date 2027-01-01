from collections.abc import Mapping

import pygit2
from pygit2.enums import FileMode

from datenstrecke.projects.repositories.commits import resolve
from datenstrecke.projects.repositories.folders import repository_open
from datenstrecke.projects.repositories.records import Merged
from datenstrecke.projects.repositories.writing import reference_move, signatures
from datenstrecke.users.models import User


def text_merge(folder: str, base: str | None, ours: str, theirs: str, path: str) -> tuple[str, bool]:
    """A three-way merge of one file. The second value says whether conflict markers remain."""
    repo = repository_open(folder)

    def entry(text: str) -> pygit2.IndexEntry:
        return pygit2.IndexEntry(path, repo.create_blob(text.encode()), FileMode.BLOB)

    ancestor = pygit2.IndexEntry(path, pygit2.Oid(hex=base), FileMode.BLOB) if base else None
    merged = repo.merge_file_from_index(ancestor, entry(ours), entry(theirs))
    text = merged if isinstance(merged, str) else merged.contents
    return text, "<<<<<<<" in text


def conflicts_read(repo: pygit2.Repository, index: pygit2.Index) -> dict[str, str]:
    """Path to the text with conflict markers. A file that one side deleted has none."""
    found = {}
    for ancestor, ours, theirs in list(index.conflicts or []):
        path = next(entry.path for entry in (ours, theirs, ancestor) if entry)
        merged = repo.merge_file_from_index(ancestor, ours, theirs) if ours and theirs else ""
        found[path] = merged if isinstance(merged, str) else merged.contents
    return found


def merge_preview(folder: str, *, source: str, target: str) -> dict[str, str]:
    """The conflicts that a merge would leave."""
    repo = repository_open(folder)
    return conflicts_read(repo, repo.merge_commits(resolve(repo, target), resolve(repo, source)))


def merge(
    folder: str,
    *,
    source: str,
    target: str,
    message: str,
    author: str,
    email: str,
    person: User | None = None,
    resolutions: Mapping[str, str] | None = None,
    move: bool = True,
) -> Merged:
    """Merge one branch into another. With conflicts left, nothing is written. Without `move`, the branch stays where
    it is, and the commit is there to be looked at."""
    repo = repository_open(folder)
    into, other = resolve(repo, target), resolve(repo, source)
    if repo.merge_base(into.id, other.id) == other.id:
        return Merged(str(into.id), {})
    index = repo.merge_commits(into, other)
    conflicts = conflicts_read(repo, index)
    for path, text in (resolutions or {}).items():
        if path in conflicts:
            del index.conflicts[path]  # type: ignore[unsupported-operation]
            index.add(pygit2.IndexEntry(path, repo.create_blob(text.encode()), FileMode.BLOB))
            del conflicts[path]
    if conflicts:
        return Merged(None, conflicts)
    tree = index.write_tree(repo)
    commit = repo.create_commit(None, *signatures(author, email, person), message, tree, [into.id, other.id])
    if move:
        reference_move(repo, target, commit, into.id)
    return Merged(str(commit), {})
