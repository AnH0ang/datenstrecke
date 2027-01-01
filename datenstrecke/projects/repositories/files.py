import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import pygit2
from django.conf import settings
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.repositories.commits import resolve
from datenstrecke.projects.repositories.folders import repository_open
from datenstrecke.projects.repositories.records import File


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
