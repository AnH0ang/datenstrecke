from collections.abc import Mapping

import pygit2
from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.outgoing import proxy_get
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.repositories.folders import repository_open, repository_path

AGREED = "refs/agreed/"
"""The branches as they were when both sides had the same. What differs from it has changed since."""
INCOMING = "refs/incoming/"
"""The branches as the git host has them."""


class HostCallbacks(pygit2.RemoteCallbacks):
    """Signs in to a git host, and hears which branches it refuses. It can take one and refuse another."""

    def __init__(self, token: str | None) -> None:
        super().__init__(credentials=pygit2.UserPass("x-access-token", token) if token else None)
        self.refused: dict[str, str] = {}

    def push_update_reference(self, refname: str, message: str | None) -> None:
        if message:
            self.refused[refname.removeprefix("refs/heads/")] = message


def repository_clone(folder: str, url: str, token: str | None) -> None:
    settings.REPOS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        repo = pygit2.clone_repository(
            url, str(repository_path(folder)), bare=True, callbacks=HostCallbacks(token), proxy=proxy_get()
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


def remote_heads(folder: str, url: str, token: str | None) -> dict[str, str]:
    """Every branch of the git host with its last commit. It costs one request."""
    remote = repository_open(folder).remotes.create_anonymous(url)
    heads = remote.list_heads(callbacks=HostCallbacks(token), proxy=proxy_get())
    prefix = "refs/heads/"
    return {str(head.name).removeprefix(prefix): str(head.oid) for head in heads if str(head.name).startswith(prefix)}


def remote_fetch(folder: str, url: str, token: str | None, names: list[str]) -> None:
    """Get the commits of some branches. The branches here stay where they are."""
    refs = [f"+refs/heads/{name}:{INCOMING}{name}" for name in names]
    if refs:
        remote = repository_open(folder).remotes.create_anonymous(url)
        remote.fetch(refs, callbacks=HostCallbacks(token), proxy=proxy_get())


def remote_push(
    folder: str, url: str, token: str | None, *, names: Mapping[str, bool], gone: list[str]
) -> dict[str, str]:
    """Send branches, and delete the ones that are gone. The answer says which ones the host refused, and why.

    The value of a name says whether it may replace what the host has. Otherwise the host takes only what continues it.
    """
    answers = HostCallbacks(token)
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
