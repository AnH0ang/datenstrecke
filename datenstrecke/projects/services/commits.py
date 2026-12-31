import tomllib
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from django.utils.translation import gettext_noop as _

from datenstrecke.core.documents import DocumentError
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.core.formatting import document_format
from datenstrecke.flows.flow import MANIFEST
from datenstrecke.flows.loading import project_load
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.services.remotes import remote_sync_start
from datenstrecke.reports.loading import reports_load
from datenstrecke.users.models import User


@dataclass(frozen=True)
class FileWrite:
    path: str
    content: str | None
    base_hash: str | None = None


@dataclass(frozen=True)
class Committed:
    commit: str
    changed: bool
    files: list[dict[str, Any]]


def path_check(path: str) -> str:
    parts = PurePosixPath(path).parts
    if not path or path.startswith("/") or ".." in parts or ".git" in parts or "\\" in path or len(path) > 300:
        raise ApplicationError(_("{path!r} is not a valid path"), code="invalid_path", values={"path": path})
    return path


def commit_create(*, project: Project, branch: str, message: str, files: list[FileWrite], actor: User) -> Committed:
    """The only write path for files. The Studio, `datenstrecke push` and notebooks all end here."""
    if branch == MAIN:
        raise ApplicationError(_("main changes only through a publish. Edit on a branch"), code="protected_branch")
    before = repositories.files_read(project.folder, branch)
    hashes = {file.path: file.hash for file in repositories.file_list(project.folder, branch)}
    writes: dict[str, str | None] = {}
    for file in files:
        path = path_check(file.path)
        if hashes.get(path) != file.base_hash:
            raise ApplicationError(
                _("{path} has a newer version on {branch}. Merge it into your edit"),
                code="stale_file",
                extra=[{"code": "stale_file", "detail": path, "attr": "files"}],
                values={"path": path, "branch": branch},
            )
        if file.content is None and path not in hashes:
            continue
        writes[path] = file_format(path=path, content=file.content)
    files_validate(before=before, writes=writes)
    commit = repositories.commit_write(
        project.folder, branch, writes, message.strip() or "Edit files", actor.label, actor.email, actor.token_maker
    )
    after = {file.path: file.hash for file in repositories.file_list(project.folder, branch)}
    if commit:
        remote_sync_start(project=project)
    return Committed(
        commit=commit or repositories.commit_get(project.folder, branch).id,
        changed=commit is not None,
        files=[{"path": path, "hash": after.get(path), "content": text} for path, text in writes.items()],
    )


def commit_revert(*, project: Project, branch: str, commit: str, actor: User) -> str:
    """Undo a commit of a branch with a new one."""
    if branch == MAIN:
        raise ApplicationError(_("main changes only through a publish"), code="protected_branch")
    created = repositories.commit_revert(project.folder, branch, commit, actor.label, actor.email, actor.token_maker)
    remote_sync_start(project=project)
    return created


def file_format(*, path: str, content: str | None) -> str | None:
    """YAML is stored in one canonical style, so hand edits and canvas edits give the same diffs."""
    if content is None or not (path == MANIFEST or path.startswith(("flows/", "reports/"))):
        return content
    try:
        return document_format(content)
    except DocumentError as error:
        raise ApplicationError(f"{path}:{error.line}: {error.message}", code="syntax") from error


def files_validate(*, before: dict[str, str], writes: dict[str, str | None]) -> None:
    """Refuse errors in the files that are saved. An error elsewhere does not block the save."""
    merged = {path: text for path, text in {**before, **writes}.items() if text is not None}
    if MANIFEST not in merged:
        raise ApplicationError(_("A project needs {manifest}"), code="no_manifest", values={"manifest": MANIFEST})
    project = project_load(merged)
    reports = [item for report in reports_load(project).values() for item in report.diagnostics]
    wrong = [item for item in [*project.errors, *reports] if item.file in writes]
    if wrong:
        first = wrong[0]
        shown = f"{first.file}:{first.line}: {f'{first.node}: ' if first.node else ''}{first.message}"
        rest = [
            {"code": item.code, "detail": f"{item.file}:{item.line}: {item.message}", "attr": item.node}
            for item in wrong[1:20]
        ]
        raise ApplicationError(shown, code="invalid_definition", extra=rest)
    if writes.get("pyproject.toml"):
        try:
            tomllib.loads(writes["pyproject.toml"])
        except tomllib.TOMLDecodeError as error:
            raise ApplicationError(f"pyproject.toml: {error}", code="syntax") from error


def file_merge(*, project: Project, branch: str, path: str, base_hash: str | None, content: str) -> dict[str, Any]:
    """An edit that was based on an older version, merged with the version that is on the branch now."""
    current, current_hash = repositories.file_read(project.folder, branch, path)
    merged, conflict = repositories.text_merge(project.folder, base_hash, content, current, path)
    return {"content": merged, "conflict": conflict, "base_hash": current_hash}
