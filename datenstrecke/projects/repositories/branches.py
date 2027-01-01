import re

import pygit2
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.repositories.commits import described, resolve
from datenstrecke.projects.repositories.folders import repository_open
from datenstrecke.projects.repositories.records import Branch
from datenstrecke.projects.repositories.writing import reference_move


def branch_check(name: str) -> None:
    allowed = r"(?!.*(\.\.|//|@\{|\.lock$|/$|\.$))[A-Za-z0-9][A-Za-z0-9._/-]{0,99}"
    if not re.fullmatch(allowed, name) or name in ("prod", "HEAD"):
        raise ApplicationError(_("{name} is not a valid branch name"), code="branch_name", values={"name": name})


def branch_find(repo: pygit2.Repository, name: str) -> pygit2.Branch:
    """A branch by its name, and no other commit."""
    if name not in repo.branches.local:
        raise ApplicationError(_("No branch {name}"), code="unknown_ref", values={"name": name})
    return repo.branches.local[name]


def branch_measured(repo: pygit2.Repository, branch: pygit2.Branch) -> Branch:
    """A branch with its last commit, and how far it is away from `main`."""
    commit = branch.peel(pygit2.Commit)
    ahead, behind = repo.ahead_behind(commit.id, resolve(repo, MAIN).id)
    return Branch(branch.branch_name, described(commit), ahead, behind)


def branch_get(folder: str, name: str) -> Branch:
    repo = repository_open(folder)
    return branch_measured(repo, branch_find(repo, name))


def branch_list(folder: str) -> list[Branch]:
    repo = repository_open(folder)
    found = [branch_measured(repo, repo.branches.local[name]) for name in repo.branches.local]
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
    branch_find(repository_open(folder), name).delete()


def branch_move(folder: str, name: str, commit: str, before: str) -> None:
    """Set a branch to a commit, if nobody else has moved it since it was at `before`."""
    reference_move(repository_open(folder), name, pygit2.Oid(hex=commit), pygit2.Oid(hex=before))
