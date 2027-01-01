from collections.abc import Iterator
from datetime import UTC, datetime

import pygit2
from django.utils.translation import gettext_noop as _
from pygit2.enums import SortMode

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.repositories.folders import repository_open
from datenstrecke.projects.repositories.records import Commit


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


def commit_get(folder: str, ref: str) -> Commit:
    return described(resolve(repository_open(folder), ref))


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
