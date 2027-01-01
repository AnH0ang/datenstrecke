import shutil
from pathlib import Path

import pygit2
from django.conf import settings

from datenstrecke.projects.models import MAIN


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


def repository_copy(source: str, folder: str) -> None:
    """`main` of another repository, with its history. The other branches and the address of its remote stay behind."""
    repository_create(folder)
    repo = repository_open(folder)
    repo.remotes.create_anonymous(str(repository_path(source))).fetch([f"+refs/heads/{MAIN}:refs/heads/{MAIN}"])
