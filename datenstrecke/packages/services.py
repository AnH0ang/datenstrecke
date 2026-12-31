import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.integrations.runtime import environment_ensure, process_wait, uv_environment, uv_room
from datenstrecke.integrations.uv import problem_of
from datenstrecke.packages.models import PackageChange
from datenstrecke.packages.requirements import (
    ENGINE,
    Requirement,
    key_of,
    requirement_build,
    requirement_parse,
    requirement_replace,
    requirements_read,
)
from datenstrecke.packages.selectors import LOCK, MANIFEST
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.runs.selectors.payloads import tenancy_get
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)

LOG_SIZE = 50_000


def package_set(
    *, project: Project, branch: str, name: str, extras: list[str], version: str, actor: User
) -> PackageChange:
    """Add a package, or change its version and its extras. Without a version, it is the newest one that fits."""
    wanted = requirement_build(name=name, extras=extras, version=version)
    if wanted.key == ENGINE and wanted.version:
        raise ApplicationError(_("The version of datenstrecke comes from the server"), code="engine_package")
    return package_change_start(
        project=project, branch=branch, action=PackageChange.Action.SET, requirement=wanted, actor=actor
    )


def package_remove(*, project: Project, branch: str, name: str, actor: User) -> PackageChange:
    """Remove a package that pyproject.toml names, with everything that only this package needs."""
    if key_of(name) == ENGINE:
        raise ApplicationError(_("The project runs on datenstrecke, so it can't be removed"), code="engine_package")
    return package_change_start(
        project=project,
        branch=branch,
        action=PackageChange.Action.REMOVE,
        requirement=requirement_build(name=name, extras=[], version=""),
        actor=actor,
    )


def package_change_start(
    *, project: Project, branch: str, action: str, requirement: Requirement, actor: User
) -> PackageChange:
    if branch == MAIN:
        raise ApplicationError(_("main changes only through a publish. Edit on a branch"), code="protected_branch")
    asked = {item.key for item in requirements_read(repositories.file_read(project.folder, branch, MANIFEST)[0])}
    if action == PackageChange.Action.REMOVE and requirement.key not in asked:
        raise ApplicationError(
            _("{manifest} on {branch} does not name {name}"),
            code="unknown_package",
            values={"manifest": MANIFEST, "branch": branch, "name": requirement.name},
        )
    if PackageChange.objects.filter(project=project, branch=branch, status__in=PackageChange.ACTIVE).exists():
        raise ApplicationError(
            _("Another change of the packages is still running on {branch}. Wait until it has ended"),
            code="packages_busy",
            values={"branch": branch},
        )
    if not temporal.pool_workers(temporal.INTERACTIVE):
        raise ApplicationError(_("The interactive pool is offline, so packages can't be changed"), code="pool_offline")
    change = PackageChange(
        project=project,
        branch=branch,
        action=action,
        name=requirement.name,
        requirement=requirement.written(),
        actor=actor,
        token_maker=actor.token_maker,
    )
    change.full_clean()
    change.save()
    transaction.on_commit(lambda: package_change_launch(change=change))
    return change


def package_change_launch(*, change: PackageChange) -> None:
    try:
        temporal.workflow_start(
            "packages", str(change.id), id=f"packages:{change.id}", pool=temporal.INTERACTIVE, fair=change.project.space
        )
    except ApplicationError as error:
        # Without this the change counts as active for ever, and nobody can start another one.
        package_change_end(change=change, error=error.message)
        raise


def package_change_end(*, change: PackageChange, error: str = "", commit: str = "") -> None:
    status = PackageChange.Status.FAILED if error else PackageChange.Status.DONE
    data = {"status": status, "error": error[:1000], "commit": commit, "finished_at": timezone.now()}
    model_update(instance=change, fields=[*data], data=data)
    log = logger.bind(change=str(change.id), project=change.project.slug, branch=change.branch, package=change.name)
    log.info("package change ended", status=status, error=change.error)


def package_change_fail(*, change_id: str, error: str) -> None:
    """For a worker that stopped in the middle. The change may have ended just before."""
    change = PackageChange.objects.select_related("project").get(id=change_id)
    if change.active:
        package_change_end(change=change, error=error)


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
            changed = [path for path, text in after.items() if before.get(path) != text]
            if changed:
                step(PackageChange.Status.INSTALLING)
                environment_ensure(folder, beat, output, space=tenancy_get(project=change.project).space)
        saved = ""
        if changed:
            step(PackageChange.Status.SAVING)
            files = [FileWrite(path, after[path], hashes.get(path)) for path in changed]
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
