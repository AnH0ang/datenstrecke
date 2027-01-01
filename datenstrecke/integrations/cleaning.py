"""Deletes the Python environments of projects that nobody needs any more. Every lockfile leaves one of about 1 GB."""

import fcntl
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path

import structlog
from django.conf import settings

from datenstrecke.integrations.environments import READY
from datenstrecke.integrations.processes import nothing, process_wait
from datenstrecke.integrations.uv import uv_environment, uv_room

logger = structlog.get_logger(__name__)

TRASH = ".trash"


def environments_delete(*, keep: set[str], unused_since: datetime) -> list[str]:
    """Delete every environment on this machine that is not kept, that has not been needed since a time, and that no
    process uses now. Returns their names."""
    root = settings.ENVIRONMENTS_DIR
    spaces = {folder: folder.name for folder in (root / "spaces").glob("*") if folder.is_dir()}
    deleted = []
    for folder, space in {root: "", **spaces}.items():
        deleted += folder_clean(folder, space=space, keep=keep, unused_since=unused_since)
    if deleted:
        logger.info("environments deleted", names=deleted)
    return deleted


def folder_clean(root: Path, *, space: str, keep: set[str], unused_since: datetime) -> list[str]:
    """The environments in one folder: those of the server, or those of a space."""
    deleted, packages = [], set()
    folders = [folder for folder in root.glob("*") if re.fullmatch(r"[0-9a-f]{16}", folder.name)]
    for folder in folders:
        if folder.name not in keep and environment_retire(folder, unused_since):
            deleted.append(folder.name)
    for folder in (root / TRASH).glob("*"):
        packages |= packages_in(folder)
        shutil.rmtree(folder, ignore_errors=True)
    for name in deleted:
        compiled = root / "bytecode" / (root / name).relative_to(root.anchor)
        shutil.rmtree(compiled, ignore_errors=True)
    left = {package for folder in folders for package in packages_in(folder)}
    cache_clean({package.rsplit("-", 1)[0] for package in packages - left}, space=space)
    return deleted


def environment_retire(folder: Path, unused_since: datetime) -> bool:
    """Take an environment out of use, unless somebody has it open or needed it lately."""
    with folder.with_suffix(".lock").open("w") as lock:
        try:
            # Whoever uses or installs it holds this lock.
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        # An environment that could not be installed has no mark.
        mark = next((path for path in (folder / READY, folder) if path.exists()), None)
        if mark is None or mark.stat().st_mtime >= unused_since.timestamp():
            return False
        # In one step, so that nobody finds half of an environment.
        trash = folder.parent / TRASH
        trash.mkdir(exist_ok=True)
        folder.rename(trash / uuid.uuid4().hex)
    return True


def packages_in(folder: Path) -> set[str]:
    """Such as `numpy-2.4.0`."""
    return {path.stem for path in folder.glob("lib/python*/site-packages/*.dist-info")}


def cache_clean(names: set[str], *, space: str) -> None:
    """The files of an environment are links into the cache of uv, so the space is free only once it forgets them."""
    if names:
        command = ["uv", "cache", "clean", *sorted(names)]
        # Packages of projects could have left links in the cache of a space, which must lead nowhere either.
        room = uv_room(space) if space else None
        code, printed = process_wait(command, Path("/"), uv_environment(Path(), space), nothing, nothing, room=room)
        if code:
            logger.warning("the cache of uv was not cleaned", error=printed[-500:])
