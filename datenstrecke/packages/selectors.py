import tomllib
from dataclasses import dataclass, field
from typing import Any

from django.utils.translation import gettext_noop as _

from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.packages.models import PackageChange
from datenstrecke.packages.requirements import ENGINE, key_of, requirements_read
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project

MANIFEST, LOCK = "pyproject.toml", "uv.lock"


@dataclass(frozen=True)
class Package:
    """A package that the project asks for, or one that came along with it."""

    name: str
    direct: bool
    """Whether pyproject.toml names it."""
    locked: str = ""
    """The version in the lockfile. Empty when it is not locked."""
    version: str = ""
    """What versions pyproject.toml allows."""
    extras: list[str] = field(default_factory=list)
    needed_by: list[str] = field(default_factory=list)
    engine: bool = False
    """Whether it runs the project. It can't be removed, and its version comes from the server."""


@dataclass(frozen=True)
class Environment:
    commit: str
    python: str
    """What versions of Python the project allows."""
    locked: bool
    """Whether there is a lockfile."""
    packages: list[Package]


def environment_get(*, project: Project, ref: str) -> Environment:
    """The Python environment on a branch: what pyproject.toml asks for, and what the lockfile makes of it."""
    commit = repositories.commit_get(project.folder, ref).id
    files = repositories.files_read(project.folder, commit)
    if MANIFEST not in files:
        raise ApplicationError(_("The project has no {manifest}"), code="unknown_file", values={"manifest": MANIFEST})
    asked = {requirement.key: requirement for requirement in requirements_read(files[MANIFEST])}
    locked = lock_read(files.get(LOCK, ""))
    needed: dict[str, set[str]] = {}
    versions: dict[str, set[str]] = {}
    for item in locked:
        versions.setdefault(item["name"], set()).add(item.get("version", ""))
        # What only an extra needs stands in a table of its own.
        groups = [item.get("dependencies", []), *item.get("optional-dependencies", {}).values()]
        for need in (need for group in groups for need in group):
            needed.setdefault(need["name"], set()).add(item["name"])
    packages = [
        Package(
            name=requirement.name,
            direct=True,
            locked=", ".join(sorted(versions.get(key, []))),
            version=requirement.version or requirement.rest.strip(),
            extras=requirement.extras,
            engine=key == ENGINE,
        )
        for key, requirement in asked.items()
    ]
    packages += [
        Package(name=name, direct=False, locked=", ".join(sorted(found)), needed_by=sorted(needed.get(name, [])))
        for name, found in sorted(versions.items())
        if name not in asked
    ]
    python = tomllib.loads(files[MANIFEST]).get("project", {}).get("requires-python", "")
    return Environment(commit=commit, python=python, locked=LOCK in files, packages=packages)


def lock_read(text: str) -> list[dict[str, Any]]:
    """The packages in a lockfile, without the project itself."""
    try:
        packages = tomllib.loads(text).get("package", [])
    except tomllib.TOMLDecodeError as error:
        raise ApplicationError(f"{LOCK}: {error}", code="syntax") from error
    own = [{"virtual": "."}, {"editable": "."}]
    return [{**item, "name": key_of(item["name"])} for item in packages if item.get("source") not in own]


def package_change_get(*, project: Project, id: Any) -> PackageChange:
    return get_object(PackageChange.objects.select_related("actor").filter(project=project), id=id)


def package_change_latest(*, project: Project, branch: str) -> PackageChange | None:
    """The change that is going on, or how the last one ended."""
    changes = PackageChange.objects.filter(project=project, branch=branch).select_related("actor")
    return changes.order_by("-created_at").first()
