import tomllib
from pathlib import PurePosixPath

from litestar.concurrency import sync_to_thread

from datenstrecke.engine.documents import DocumentError
from datenstrecke.engine.flow import MANIFEST
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.loading import project_load
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.projects.definitions import definition_at
from datenstrecke.server.domain.projects.schemas import Committed, FileMerged, FileWrite, FileWritten
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError


def path_check(path: str) -> str:
    parts = PurePosixPath(path).parts
    if not path or path.startswith("/") or ".." in parts or ".git" in parts or "\\" in path or len(path) > 300:
        raise ApplicationError(f"{path!r} is not a valid path", code="invalid_path")
    return path


async def commit_create(
    project: m.Project, *, branch: str, message: str, files: list[FileWrite], actor: m.User
) -> Committed:
    """The only write path for files. The Studio, `datenstrecke push` and notebooks all end here."""
    return await sync_to_thread(files_commit, project.slug, branch, message, files, actor)


def files_commit(slug: str, branch: str, message: str, files: list[FileWrite], actor: m.User) -> Committed:
    if branch == m.MAIN:
        raise ApplicationError("main changes only through a publish. Edit on a branch", code="protected_branch")
    before = definition_at(slug, branch).files
    hashes = {file.path: file.hash for file in repositories.file_list(slug, branch)}
    writes: dict[str, str | None] = {}
    for file in files:
        path = path_check(file.path)
        if hashes.get(path) != file.base_hash:
            raise ApplicationError(
                f"{path} has a newer version on {branch}. Merge it into your edit",
                code="stale_file",
                extra=[{"code": "stale_file", "detail": path, "attr": "files"}],
            )
        if file.content is None and path not in hashes:
            continue
        writes[path] = file_format(path, file.content)
    files_validate({**before}, writes)
    commit = repositories.commit_write(slug, branch, writes, message.strip() or "Edit files", actor.label, actor.email)
    after = {file.path: file.hash for file in repositories.file_list(slug, branch)}
    return Committed(
        commit=commit or repositories.commit_get(slug, branch).id,
        changed=commit is not None,
        files=[FileWritten(path, after.get(path), text) for path, text in writes.items()],
    )


async def commit_revert(project: m.Project, *, branch: str, commit: str, actor: m.User) -> str:
    """Undo a commit of a branch with a new one."""
    if branch == m.MAIN:
        raise ApplicationError("main changes only through a publish", code="protected_branch")
    return await sync_to_thread(repositories.commit_revert, project.slug, branch, commit, actor.label, actor.email)


def file_format(path: str, content: str | None) -> str | None:
    """YAML is stored in one canonical style, so hand edits and canvas edits give the same diffs."""
    if content is None or not (path == MANIFEST or path.startswith("flows/")):
        return content
    try:
        return document_format(content)
    except DocumentError as error:
        raise ApplicationError(f"{path}:{error.line}: {error.message}", code="syntax") from error


def files_validate(before: dict[str, str], writes: dict[str, str | None]) -> None:
    """Refuse errors in the files that are saved. An error elsewhere does not block the save."""
    merged = {path: text for path, text in {**before, **writes}.items() if text is not None}
    if MANIFEST not in merged:
        raise ApplicationError(f"A project needs {MANIFEST}", code="no_manifest")
    wrong = [item for item in project_load(merged).errors if item.file in writes]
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


def file_merge(slug: str, branch: str, path: str, base_hash: str | None, content: str) -> FileMerged:
    """An edit that was based on an older version, merged with the version that is on the branch now."""
    current, current_hash = repositories.file_read(slug, branch, path)
    merged, conflict = repositories.text_merge(slug, base_hash, content, current, path)
    return FileMerged(merged, conflict, current_hash)
