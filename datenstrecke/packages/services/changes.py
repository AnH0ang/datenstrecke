import structlog
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.packages.models import PackageChange
from datenstrecke.packages.requirements import ENGINE, Requirement, key_of, requirement_build, requirements_read
from datenstrecke.packages.selectors import MANIFEST
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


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
