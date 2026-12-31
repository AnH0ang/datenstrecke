"""pygit2 on bare repositories. Nothing else in the server touches git."""

import os
import re
import shutil
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pygit2
from django.conf import settings
from django.utils.translation import gettext_noop as _
from pygit2.enums import FileMode, SortMode

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.outgoing import proxy_get
from datenstrecke.projects.models import MAIN
from datenstrecke.users.models import User

NOBODY = "datenstrecke@localhost"
"""The address in a commit of an account that has none, such as a service account."""
SYNC = "git-sync@localhost"
"""The address in a merge that only brings the two sides of a branch together. Nobody stands behind it."""

AGREED = "refs/agreed/"
"""The branches as they were when both sides had the same. What differs from it has changed since."""
INCOMING = "refs/incoming/"
"""The branches as the git host has them."""


@dataclass(frozen=True)
class File:
    path: str
    hash: str
    size: int


@dataclass(frozen=True)
class Commit:
    id: str
    message: str
    author: str
    email: str
    committer: str
    """The address of the person who stands behind the author: for a service token, whoever made it."""
    created_at: datetime
    parents: list[str]


@dataclass(frozen=True)
class Branch:
    name: str
    commit: Commit
    ahead: int
    behind: int


@dataclass(frozen=True)
class Merged:
    commit: str | None
    conflicts: dict[str, str]
    """Path to the text with conflict markers."""


def repository_path(folder: str) -> Path:
    return settings.REPOS_DIR / f"{folder}.git"


def repository_open(folder: str) -> pygit2.Repository:
    return pygit2.Repository(str(repository_path(folder)))


def repository_create(folder: str) -> None:
    settings.REPOS_DIR.mkdir(parents=True, exist_ok=True)
    pygit2.init_repository(str(repository_path(folder)), bare=True, initial_head=MAIN)


def repository_delete(folder: str) -> None:
    shutil.rmtree(repository_path(folder), ignore_errors=True)
    shutil.rmtree(settings.REPOS_DIR / "checkouts" / folder, ignore_errors=True)


def callbacks(token: str | None) -> pygit2.RemoteCallbacks:
    return pygit2.RemoteCallbacks(credentials=pygit2.UserPass("x-access-token", token) if token else None)


def repository_clone(folder: str, url: str, token: str | None) -> None:
    settings.REPOS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        repo = pygit2.clone_repository(
            url, str(repository_path(folder)), bare=True, callbacks=callbacks(token), proxy=proxy_get()
        )
    except pygit2.GitError as error:
        raise ApplicationError(
            _("Cannot clone {url}: {error}"), code="clone_failed", values={"url": url, "error": error}
        ) from error
    if repo.head_is_unborn:
        raise ApplicationError(_("{url} has no commits yet"), code="empty_remote", values={"url": url})
    # `main` is the branch that prod follows, whatever the remote calls its default.
    repo.references.create(f"refs/heads/{MAIN}", repo.head.target, force=True)
    repo.set_head(f"refs/heads/{MAIN}")


def repository_copy(source: str, folder: str) -> None:
    """`main` of another repository, with its history. The other branches and the address of its remote stay behind."""
    repository_create(folder)
    repo = repository_open(folder)
    repo.remotes.create_anonymous(str(repository_path(source))).fetch([f"+refs/heads/{MAIN}:refs/heads/{MAIN}"])


class PushCallbacks(pygit2.RemoteCallbacks):
    """A server can take one branch and refuse another. It says so only here."""

    def __init__(self, token: str | None) -> None:
        super().__init__(credentials=pygit2.UserPass("x-access-token", token) if token else None)
        self.refused: dict[str, str] = {}

    def push_update_reference(self, refname: str, message: str | None) -> None:
        if message:
            self.refused[refname.removeprefix("refs/heads/")] = message


def remote_heads(folder: str, url: str, token: str | None) -> dict[str, str]:
    """Every branch of the git host with its last commit. It costs one request."""
    remote = repository_open(folder).remotes.create_anonymous(url)
    heads = remote.list_heads(callbacks=callbacks(token), proxy=proxy_get())
    prefix = "refs/heads/"
    return {str(head.name).removeprefix(prefix): str(head.oid) for head in heads if str(head.name).startswith(prefix)}


def remote_fetch(folder: str, url: str, token: str | None, names: list[str]) -> None:
    """Get the commits of some branches. The branches here stay where they are."""
    refs = [f"+refs/heads/{name}:{INCOMING}{name}" for name in names]
    if refs:
        repository_open(folder).remotes.create_anonymous(url).fetch(refs, callbacks=callbacks(token), proxy=proxy_get())


def remote_push(
    folder: str, url: str, token: str | None, *, names: Mapping[str, bool], gone: list[str]
) -> dict[str, str]:
    """Send branches, and delete the ones that are gone. The answer says which ones the host refused, and why.

    The value of a name says whether it may replace what the host has. Otherwise the host takes only what continues it.
    """
    answers = PushCallbacks(token)
    refs = [f"{'+' if replace else ''}refs/heads/{name}:refs/heads/{name}" for name, replace in names.items()]
    refs += [f":refs/heads/{name}" for name in gone]
    if refs:
        remote = repository_open(folder).remotes.create_anonymous(url)
        remote.push(refs, callbacks=answers, proxy=proxy_get())
    return answers.refused


def heads_under(folder: str, prefix: str) -> dict[str, str]:
    """Names to commits, for the branches or for what is remembered of the git host."""
    references = repository_open(folder).references
    return {name.removeprefix(prefix): str(references[name].target) for name in references if name.startswith(prefix)}


def head_set(folder: str, name: str, commit: str | None) -> None:
    """Remember a commit under a full name such as `refs/agreed/main`, or forget it."""
    references = repository_open(folder).references
    if commit:
        references.create(name, pygit2.Oid(hex=commit), force=True)
    elif name in references:
        references.delete(name)


def commit_known(folder: str, commit: str) -> bool:
    return commit in repository_open(folder)


def related(folder: str, one: str, other: str) -> bool:
    """Whether two commits have a past in common."""
    repo = repository_open(folder)
    return repo.merge_base(resolve(repo, one).id, resolve(repo, other).id) is not None


def contained(folder: str, commit: str, branch: str) -> bool:
    """Whether a branch has a commit already."""
    repo = repository_open(folder)
    head = resolve(repo, branch).id
    return str(head) == commit or repo.descendant_of(head, commit)


def continues(folder: str, newer: str, older: str) -> bool:
    """Whether a commit has another one in its past."""
    return repository_open(folder).descendant_of(newer, older)


def branch_check(name: str) -> None:
    allowed = r"(?!.*(\.\.|//|@\{|\.lock$|/$|\.$))[A-Za-z0-9][A-Za-z0-9._/-]{0,99}"
    if not re.fullmatch(allowed, name) or name in ("prod", "HEAD"):
        raise ApplicationError(_("{name} is not a valid branch name"), code="branch_name", values={"name": name})


def resolve(repo: pygit2.Repository, ref: str) -> pygit2.Commit:
    """A branch, or a commit by its id."""
    branch = repo.branches.local.get(ref)
    try:
        found = branch.peel(pygit2.Commit) if branch else repo.revparse_single(ref).peel(pygit2.Commit)
    except (KeyError, ValueError, pygit2.GitError) as error:
        raise ApplicationError(_("No branch or commit {ref}"), code="unknown_ref", values={"ref": ref}) from error
    return found


def described(commit: pygit2.Commit) -> Commit:
    return Commit(
        id=str(commit.id),
        message=commit.message.strip(),
        author=commit.author.name,
        email=commit.author.email,
        committer=commit.committer.email,
        created_at=datetime.fromtimestamp(commit.commit_time, UTC),
        parents=[str(parent) for parent in commit.parent_ids],
    )


def blobs(repo: pygit2.Repository, tree: pygit2.Tree, prefix: str = "") -> Iterator[tuple[str, pygit2.Blob]]:
    for entry in tree:
        path = f"{prefix}{entry.name}"
        # Git writes no such name, but somebody else's repository can hold one. It would lead out of a checkout.
        if entry.name in ("", ".", "..") or "/" in str(entry.name):
            raise ApplicationError(_("{path!r} is not a valid path"), code="invalid_path", values={"path": path})
        if isinstance(entry, pygit2.Tree):
            yield from blobs(repo, entry, f"{path}/")
        elif isinstance(entry, pygit2.Blob):
            yield path, entry


def commit_get(folder: str, ref: str) -> Commit:
    return described(resolve(repository_open(folder), ref))


def file_list(folder: str, ref: str) -> list[File]:
    repo = repository_open(folder)
    return [File(path, str(blob.id), blob.size) for path, blob in blobs(repo, resolve(repo, ref).tree)]


def files_read(folder: str, ref: str) -> dict[str, str]:
    """Every text file up to 5 MiB, as the engine wants a project."""
    repo = repository_open(folder)
    return {
        path: blob.data.decode("utf-8", errors="replace")
        for path, blob in blobs(repo, resolve(repo, ref).tree)
        if not blob.is_binary and blob.size <= 5 * 1024 * 1024
    }


def file_read(folder: str, ref: str, path: str) -> tuple[str, str]:
    """Text and hash of one file."""
    repo = repository_open(folder)
    try:
        blob = resolve(repo, ref).tree[path]
    except KeyError as error:
        raise ApplicationError(
            _("No file {path} on {ref}"), code="unknown_file", values={"path": path, "ref": ref}
        ) from error
    if not isinstance(blob, pygit2.Blob) or blob.is_binary:
        raise ApplicationError(_("{path} is not a text file"), code="binary_file", values={"path": path})
    return blob.data.decode("utf-8", errors="replace"), str(blob.id)


def signature(name: str, email: str) -> pygit2.Signature:
    return pygit2.Signature(name or email or "datenstrecke", email or NOBODY)


def signatures(author: str, email: str, person: User | None) -> tuple[pygit2.Signature, pygit2.Signature]:
    """The author of a commit, and as its committer the person who stands behind a service account."""
    who = signature(author, email)
    return who, signature(person.label, person.email) if person else who


def commit_write(
    folder: str,
    branch: str,
    files: Mapping[str, str | None],
    message: str,
    author: str,
    email: str,
    person: User | None = None,
) -> str | None:
    """Commit texts to a branch. None deletes a file. Returns None when nothing changes."""
    repo = repository_open(folder)
    # `is_empty` depends on the default branch that git is configured with, so it is not asked.
    parent = None if repo.head_is_unborn else resolve(repo, branch)
    index = pygit2.Index()
    if parent:
        index.read_tree(parent.tree)
    for path, text in files.items():
        if text is None:
            index.remove(path)
        else:
            index.add(pygit2.IndexEntry(path, repo.create_blob(text.encode()), FileMode.BLOB))
    tree = index.write_tree(repo)
    if parent and tree == parent.tree.id:
        return None
    who = signatures(author, email, person)
    commit = repo.create_commit(None, *who, message, tree, [parent.id] if parent else [])
    reference_move(repo, branch, commit, parent.id if parent else None)
    return str(commit)


def reference_move(repo: pygit2.Repository, branch: str, commit: pygit2.Oid, before: pygit2.Oid | None) -> None:
    """Move a branch only if nobody else has moved it meanwhile."""
    name = f"refs/heads/{branch}"
    now = repo.references.get(name)
    if (now.target if now else None) != before:
        raise ApplicationError(_("The branch has a newer commit. Load it and try again"), code="stale_branch")
    repo.references.create(name, commit, force=True)


def branch_list(folder: str) -> list[Branch]:
    repo = repository_open(folder)
    main = resolve(repo, MAIN)
    found = []
    for name in repo.branches.local:
        commit = resolve(repo, name)
        ahead, behind = repo.ahead_behind(commit.id, main.id)
        found.append(Branch(name, described(commit), ahead, behind))
    return sorted(found, key=lambda item: (item.name != MAIN, -item.commit.created_at.timestamp()))


def branch_exists(folder: str, name: str) -> bool:
    return name in repository_open(folder).branches.local


def branch_create(folder: str, name: str, start: str) -> str:
    repo = repository_open(folder)
    if name in repo.branches.local:
        raise ApplicationError(_("The branch {name} exists already"), code="branch_exists", values={"name": name})
    try:
        commit = resolve(repo, start)
        repo.branches.local.create(name, commit)
    except (ValueError, pygit2.GitError) as error:
        raise ApplicationError(
            _("Cannot create {name}: {error}"), code="branch_name", values={"name": name, "error": error}
        ) from error
    return str(commit.id)


def branch_delete(folder: str, name: str) -> None:
    repo = repository_open(folder)
    if name not in repo.branches.local:
        raise ApplicationError(_("No branch {name}"), code="unknown_ref", values={"name": name})
    repo.branches.local.delete(name)


def commit_list(folder: str, ref: str, limit: int = 50) -> list[Commit]:
    repo = repository_open(folder)
    walker = repo.walk(resolve(repo, ref).id, SortMode.TOPOLOGICAL | SortMode.TIME)
    return [described(commit) for commit, _ in zip(walker, range(limit), strict=False)]


def commit_list_past(folder: str, branch: str) -> Iterator[Commit]:
    """Every commit that a branch has pointed to, newest first. What a merge brought along is left out."""
    commit = resolve(repository_open(folder), branch)
    while True:
        yield described(commit)
        if not commit.parents:
            return
        commit = commit.parents[0]


def commit_list_ahead(folder: str, ref: str) -> list[Commit]:
    """Every commit that a branch or commit has and `main` has not, newest first."""
    repo = repository_open(folder)
    walker = repo.walk(resolve(repo, ref).id, SortMode.TOPOLOGICAL | SortMode.TIME)
    walker.hide(resolve(repo, MAIN).id)
    return [described(commit) for commit in walker]


def merge_base(folder: str, one: str, other: str) -> str:
    repo = repository_open(folder)
    base = repo.merge_base(resolve(repo, one).id, resolve(repo, other).id)
    if base is None:
        raise ApplicationError(
            _("{one} and {other} have no common history"), code="unrelated", values={"one": one, "other": other}
        )
    return str(base)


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


def branch_move(folder: str, name: str, commit: str, before: str) -> None:
    """Set a branch to a commit, if nobody else has moved it since it was at `before`."""
    reference_move(repository_open(folder), name, pygit2.Oid(hex=commit), pygit2.Oid(hex=before))


def commit_revert(folder: str, branch: str, commit: str, author: str, email: str, person: User | None = None) -> str:
    repo = repository_open(folder)
    head, wrong = resolve(repo, branch), resolve(repo, commit)
    if not wrong.parent_ids:
        raise ApplicationError(
            _("The first commit cannot be reverted, because nothing came before it"), code="first_commit"
        )
    options = {"mainline": 1} if len(wrong.parent_ids) > 1 else {}
    index = repo.revert_commit(wrong, head, **options)
    if index.conflicts:
        raise ApplicationError(_("Later commits changed the same lines. Edit the files instead"), code="conflict")
    tree = index.write_tree(repo)
    if tree == head.tree.id:
        raise ApplicationError(_("Nothing is left to revert"), code="nothing_to_do")
    title = wrong.message.strip().split("\n")[0]
    who = signatures(author, email, person)
    created = repo.create_commit(None, *who, f"Revert “{title}”", tree, [head.id])
    reference_move(repo, branch, created, head.id)
    return str(created)


def checkout(folder: str, commit: str) -> Path:
    """The files of a commit on disk. A checkout is keyed by its commit and never changes."""
    repo = repository_open(folder)
    # The id and never the text that came in, which could name a branch, or lead to the checkouts of another project.
    commit = str(resolve(repo, commit).id)
    target = settings.REPOS_DIR / "checkouts" / folder / commit
    if target.exists():
        return target
    partial = target.with_name(f"{commit}.{uuid.uuid4().hex[:8]}")
    for path, blob in blobs(repo, resolve(repo, commit).tree):
        file = partial / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(blob.data)
    partial.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(partial, target)
    except OSError:
        # Another worker was faster.
        shutil.rmtree(partial, ignore_errors=True)
    return target


def commit_undone(folder: str, commit: str) -> dict[str, str | None]:
    """The files that a commit changed, with the text they had before it. A file that it added had none."""
    repo = repository_open(folder)
    found = resolve(repo, commit)
    if not found.parents:
        return dict.fromkeys(path for path, _ in blobs(repo, found.tree))
    before = files_read(folder, str(found.parents[0].id))
    difference = repo.diff(found.parents[0], found)
    return {
        path: before.get(path) for delta in difference.deltas for path in (delta.old_file.path, delta.new_file.path)
    }
