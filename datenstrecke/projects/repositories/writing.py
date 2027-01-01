from collections.abc import Mapping

import pygit2
from django.utils.translation import gettext_noop as _
from pygit2.enums import FileMode

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.repositories.commits import resolve
from datenstrecke.projects.repositories.folders import repository_open
from datenstrecke.users.models import User

NOBODY = "datenstrecke@localhost"
"""The address in a commit of an account that has none, such as a service account."""
SYNC = "git-sync@localhost"
"""The address in a merge that only brings the two sides of a branch together. Nobody stands behind it."""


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
