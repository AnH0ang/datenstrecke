"""The dependencies in pyproject.toml, as far as the Studio changes them: a name, extras and a version."""

import re
import tomllib
from dataclasses import dataclass, field

from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError

ENGINE = "datenstrecke"
"""The package that runs the project. Its version comes from the server, and only its extras are a choice."""
NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
CLAUSE = r"(?:~=|===?|!=|<=|>=|<|>)\s*[A-Za-z0-9.*+!_-]+"


@dataclass(frozen=True)
class Requirement:
    """One entry of `dependencies`."""

    name: str
    extras: list[str] = field(default_factory=list)
    version: str = ""
    """What versions are allowed, such as `>=2,<3`. Empty allows all of them."""
    rest: str = ""
    """A marker such as `; sys_platform == 'linux'`, or an address after an @. The Studio keeps it."""
    text: str = ""
    """How it stands in the file."""

    @property
    def key(self) -> str:
        return key_of(self.name)

    def written(self) -> str:
        return f"{self.name}{f'[{",".join(self.extras)}]' if self.extras else ''}{self.version}{self.rest}"


def key_of(name: str) -> str:
    """Python takes `Scikit_Learn` and `scikit-learn` for the same package."""
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_parse(text: str) -> Requirement:
    found = re.fullmatch(rf"\s*({NAME})\s*(?:\[([^\]]*)\])?\s*([^;@]*?)\s*([;@].*)?", text, re.DOTALL)
    if not found:
        raise ApplicationError(_("pyproject.toml: {text!r} is not a dependency"), code="syntax", values={"text": text})
    name, extras, version, rest = found.groups()
    listed = [extra.strip() for extra in (extras or "").split(",") if extra.strip()]
    return Requirement(name, listed, version, f" {rest}" if rest else "", text)


def requirement_build(*, name: str, extras: list[str], version: str) -> Requirement:
    """A requirement from what somebody typed in. A bare version means exactly that one."""
    wanted = re.sub(r"\s+", "", version)
    if re.fullmatch(r"\d[A-Za-z0-9.*+!_-]*", wanted):
        wanted = f"=={wanted}"
    if not re.fullmatch(NAME, name):
        raise ApplicationError(_("{name!r} is not the name of a package"), code="package_name", values={"name": name})
    if wanted and not re.fullmatch(rf"{CLAUSE}(?:,{CLAUSE})*", wanted):
        raise ApplicationError(
            _("{version!r} is not a version. Write one such as 2.1 or >=2,<3"),
            code="package_version",
            values={"version": version},
        )
    for extra in extras:
        if not re.fullmatch(NAME, extra):
            raise ApplicationError(
                _("{extra!r} is not the name of an extra"), code="package_extra", values={"extra": extra}
            )
    return Requirement(name, extras, wanted)


def requirements_read(pyproject: str) -> list[Requirement]:
    try:
        project = tomllib.loads(pyproject).get("project", {})
    except tomllib.TOMLDecodeError as error:
        raise ApplicationError(f"pyproject.toml: {error}", code="syntax") from error
    return [requirement_parse(text) for text in project.get("dependencies", [])]


def requirement_replace(pyproject: str, before: Requirement, after: Requirement) -> str:
    """Another text in the place of a dependency. Everything else of the file stays as somebody wrote it."""
    pattern = re.compile(rf"""(["']){re.escape(before.text)}\1""")
    if len(pattern.findall(pyproject)) != 1:
        raise ApplicationError(
            _("{name} stands in pyproject.toml in a way that only a person can change. Edit it in Files"),
            code="package_entry",
            values={"name": before.name},
        )
    quote = '"' if '"' not in after.written() else "'"
    return pattern.sub(lambda _: f"{quote}{after.written()}{quote}", pyproject)
