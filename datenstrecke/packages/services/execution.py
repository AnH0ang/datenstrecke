"""The worker's side of a change: edit the dependencies, lock and install them, and commit the result."""

import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.environments import environment_ensure
from datenstrecke.integrations.processes import process_wait
from datenstrecke.integrations.uv import problem_of, uv_environment, uv_room
from datenstrecke.packages.models import PackageChange
from datenstrecke.packages.requirements import (
    ENGINE,
    Requirement,
    key_of,
    requirement_parse,
    requirement_replace,
    requirements_read,
)
from datenstrecke.packages.selectors import LOCK, MANIFEST
from datenstrecke.packages.services.changes import package_change_end
from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.runs.selectors.payloads import tenancy_get

LOG_SIZE = 50_000


def package_change_execute(*, change_id: str, beat: Callable[[], None]) -> str:
    """The worker's side: lock the versions, install them once, and only then commit both files.

    A package that can't be installed is never committed, so that no build of the branch fails because of it.
    """
    change = PackageChange.objects.select_related("project", "actor", "token_maker").get(id=change_id)
    stored, branch = change.project.folder, change.branch
    change.actor.token_maker = change.token_maker

    def step(status: str, **more: Any) -> None:
        data = {"status": status, **more}
        model_update(instance=change, fields=[*data], data=data)

    def output(text: str) -> None:
        # A download prints little for minutes, so each part is shown as soon as it is there.
        change.log = (change.log + text)[-LOG_SIZE:]
        change.save(update_fields=["log", "updated_at"])

    step(PackageChange.Status.LOCKING, started_at=timezone.now())
    try:
        commit = repositories.commit_get(stored, branch).id
        hashes = {file.path: file.hash for file in repositories.file_list(stored, commit)}
        before = repositories.files_read(stored, commit)
        with tempfile.TemporaryDirectory(prefix="datenstrecke-packages-") as home:
            # The whole project, because a dependency can be a folder in it.
            folder = Path(home) / "project"
            shutil.copytree(repositories.checkout(stored, commit), folder)
            packages_edit(change=change, folder=folder, beat=beat, output=output)
            after = {path: text_read(folder / path) for path in (MANIFEST, LOCK)}
            changed = {path: text for path, text in after.items() if before.get(path) != text}
            if changed:
                step(PackageChange.Status.INSTALLING)
                environment_ensure(folder, beat, output, space=tenancy_get(project=change.project).space)
        saved = ""
        if changed:
            step(PackageChange.Status.SAVING)
            files = [FileWrite(path, text, hashes.get(path)) for path, text in changed.items()]
            message = change_message(change=change, known=before.get(MANIFEST, ""))
            saved = commit_create(
                project=change.project, branch=branch, message=message, files=files, actor=change.actor
            ).commit
    except ApplicationError as error:
        reason = (
            f"Somebody else changed the packages on {branch} meanwhile. Try again"
            if error.code == "stale_file"
            else error.message
        )
        package_change_end(change=change, error=reason)
        return PackageChange.Status.FAILED
    package_change_end(change=change, commit=saved)
    return PackageChange.Status.DONE


def packages_edit(
    *, change: PackageChange, folder: Path, beat: Callable[[], None], output: Callable[[str], None]
) -> None:
    """Change pyproject.toml and uv.lock in a folder. Every other package keeps its version if it can."""
    manifest, space = folder / MANIFEST, tenancy_get(project=change.project).space
    wanted = requirement_parse(change.requirement)
    known = [item for item in requirements_read(manifest.read_text()) if item.key == wanted.key]
    if change.action == PackageChange.Action.REMOVE:
        uv_run(["remove", "--no-sync", wanted.name], folder=folder, space=space, beat=beat, output=output)
    elif not known:
        uv_run(["add", "--no-sync", wanted.written()], folder=folder, space=space, beat=beat, output=output)
    else:
        # `uv add` keeps the extras and the version that are there, so the entry is replaced here.
        entry = known[0]
        version = entry.version if entry.key == ENGINE else wanted.version
        after = Requirement(entry.name, wanted.extras, version, entry.rest)
        manifest.write_text(requirement_replace(manifest.read_text(), entry, after))
        uv_run(["lock", "--upgrade-package", entry.name], folder=folder, space=space, beat=beat, output=output)


def text_read(file: Path) -> str:
    """A file that uv has written. Building a package runs its code, which could have put a link in its place."""
    if file.is_symlink() or not file.is_file():
        raise ApplicationError(_("{name} is gone"), code="packages", values={"name": file.name})
    return file.read_text()


def uv_run(
    arguments: list[str], *, folder: Path, space: str, beat: Callable[[], None], output: Callable[[str], None]
) -> None:
    """Run uv in the folder of a project. It changes the files there and installs nothing."""
    code, printed = process_wait(
        ["uv", *arguments],
        folder,
        uv_environment(folder / ".venv", space),
        beat,
        output,
        room=uv_room(space, write=(folder,)),
    )
    # An extra that does not exist is only a warning of uv, but nobody would see it.
    if code or "does not have an extra named" in printed:
        raise ApplicationError(problem_of(printed), code="packages")


def change_message(*, change: PackageChange, known: str) -> str:
    if change.action == PackageChange.Action.REMOVE:
        return f"Remove the package {change.name}"
    names = {item.key for item in requirements_read(known)}
    return f"{'Change' if key_of(change.name) in names else 'Add'} the package {change.requirement}"
