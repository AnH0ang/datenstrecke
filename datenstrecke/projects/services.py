import re
import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

import pygit2
import structlog
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.documents import DocumentError, document_format
from datenstrecke.engine.project import MANIFEST, project_load
from datenstrecke.engine.templates import template_files, template_seed
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, MergeRequest, Project
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,199}$")
YAML_AREAS = ("flows/", "tests/")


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
        raise ApplicationError(f"{path!r} is not a valid path", code="invalid_path")
    return path


def path_is_code(path: str) -> bool:
    """Whether changing a file means running arbitrary code. Flows, tests and the manifest do not."""
    return path != MANIFEST and not path.startswith(YAML_AREAS)


def data_folder(project: Project) -> Path:
    """The folder of a project on the server's own volume: uploads and `local` connections."""
    return settings.LOCAL_DATA_DIR / project.slug


@transaction.atomic
def project_create(
    *,
    slug: str,
    actor: User,
    description: str = "",
    template: str = "empty",
    remote_url: str = "",
    remote_token: str = "",
) -> Project:
    from datenstrecke.access.models import Role
    from datenstrecke.access.services import binding_set
    from datenstrecke.users.services import service_account_create

    project = Project(
        slug=slug, description=description, remote_url=remote_url, remote_token=remote_token, created_by=actor
    )
    project.full_clean()
    project.save()
    try:
        repository_fill(project=project, template=template, actor=actor)
    except Exception:
        # The database rolls back by itself, the disk does not.
        repositories.repository_delete(slug)
        shutil.rmtree(data_folder(project), ignore_errors=True)
        raise
    project_describe(project=project)
    binding_set(role=Role.objects.get(name="admin"), project=project, environments="all", actor=None, user=actor)
    account = service_account_create(project=project, name="trigger")
    binding_set(role=Role.objects.get(name="trigger"), project=project, environments="prod", actor=None, user=account)
    logger.info("project created", project=slug, template=template, cloned=bool(remote_url))
    return project


def repository_fill(*, project: Project, template: str, actor: User) -> None:
    """The first commit: a clone of a remote, or the files of a template with its demo data."""
    from datenstrecke.connections.services import connection_set

    slug = project.slug
    if project.remote_url:
        remote_check(project.remote_url)
        repositories.repository_clone(slug, project.remote_url, project.remote_token)
        return
    files = template_files(template, slug, source=str(settings.PACKAGE_DIR))
    if project.description:
        files[MANIFEST] = manifest_describe(files[MANIFEST], project.description)
    repositories.repository_create(slug)
    repositories.commit_write(slug, MAIN, files, "Create the project", actor.label, actor.email)
    template_seed(template, data_folder(project))
    if template == "churn":
        for name, prod, dev in (("lake", "lake", "lake"), ("warehouse", "warehouse/prod", "warehouse/dev")):
            bindings = {"prod": {"type": "local", "root": prod}, "dev": {"type": "local", "root": dev}}
            connection_set(project=project, name=name, description="Demo data", bindings=bindings)


def manifest_describe(text: str, description: str) -> str:
    from io import StringIO

    from datenstrecke.engine.documents import document_load, yaml_new

    document = document_load(text)
    document["description"] = description
    stream = StringIO()
    yaml_new().dump(document, stream)
    return document_format(stream.getvalue())


def remote_check(url: str) -> None:
    """Only addresses on the network. A path or file:// would read the server's own disk."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ApplicationError("Give an https address without a user name or password", code="remote_url")


def project_describe(*, project: Project) -> None:
    manifest = project_load(repositories.files_read(project.slug, MAIN)).manifest
    if manifest:
        project.description = manifest.description[:500]
        project.save(update_fields=["description", "updated_at"])


@transaction.atomic
def project_update(*, project: Project, values: dict[str, Any]) -> Project:
    if values.get("remote_url"):
        remote_check(values["remote_url"])
    for name, value in values.items():
        setattr(project, name, value)
    project.full_clean()
    project.save()
    return project


@transaction.atomic
def project_delete(*, project: Project) -> None:
    from datenstrecke.integrations.store import store_open

    slug, folder = project.slug, data_folder(project)
    store = store_open(slug)

    def files_delete() -> None:
        repositories.repository_delete(slug)
        shutil.rmtree(folder, ignore_errors=True)
        root = f"{store.base.rstrip('/')}/{slug}"
        if store.files.exists(root):
            store.files.rm(root, recursive=True)
        logger.info("project deleted", project=slug)

    # Runs and snapshots point at the accounts of the project, so they go first.
    project.runs.all().delete()
    project.delete()
    transaction.on_commit(files_delete)


def remote_push(*, project: Project) -> None:
    """Copy the branches to the connected git host. A failure is shown in the settings and stops nothing."""
    if not project.remote_url:
        return
    try:
        repositories.repository_push(project.slug, project.remote_url, project.remote_token)
        project.remote_synced_at, project.remote_error = timezone.now(), ""
    except pygit2.GitError as error:
        project.remote_error = str(error)[:500]
        logger.warning("push to the git host failed", project=project.slug, error=project.remote_error)
    project.save(update_fields=["remote_synced_at", "remote_error", "updated_at"])


def commit_create(*, project: Project, branch: str, message: str, files: list[FileWrite], actor: User) -> Committed:
    """The only write path for files. The Studio, `datenstrecke push` and notebooks all end here."""
    if branch == MAIN:
        raise ApplicationError("main changes only through a publish. Edit on a branch", code="protected_branch")
    before = repositories.files_read(project.slug, branch)
    hashes = {file.path: file.hash for file in repositories.file_list(project.slug, branch)}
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
    files_validate(before=before, writes=writes)
    commit = repositories.commit_write(
        project.slug, branch, writes, message.strip() or "Edit files", actor.label, actor.email
    )
    after = {file.path: file.hash for file in repositories.file_list(project.slug, branch)}
    return Committed(
        commit=commit or repositories.commit_get(project.slug, branch).id,
        changed=commit is not None,
        files=[{"path": path, "hash": after.get(path), "content": text} for path, text in writes.items()],
    )


def file_format(path: str, content: str | None) -> str | None:
    """YAML is stored in one canonical style, so hand edits and canvas edits give the same diffs."""
    if content is None or not (path == MANIFEST or path.startswith("flows/")):
        return content
    try:
        return document_format(content)
    except DocumentError as error:
        raise ApplicationError(f"{path}:{error.line}: {error.message}", code="syntax") from error


def files_validate(*, before: dict[str, str], writes: dict[str, str | None]) -> None:
    """Refuse errors in the files that are saved. An error elsewhere does not block the save."""
    merged = {path: text for path, text in {**before, **writes}.items() if text is not None}
    if MANIFEST not in merged:
        raise ApplicationError(f"A project needs {MANIFEST}", code="no_manifest")
    definition = project_load(merged)
    wrong = [item for item in definition.diagnostics if item.severity == "error" and item.file in writes]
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
    current, current_hash = repositories.file_read(project.slug, branch, path)
    merged, conflict = repositories.text_merge(project.slug, base_hash, content, current, path)
    return {"content": merged, "conflict": conflict, "base_hash": current_hash}


@transaction.atomic
def branch_create(*, project: Project, name: str, start: str = MAIN) -> str:
    """A branch with its own environment. It starts with the pointers of the environment it comes from."""
    from datenstrecke.runs.services import pointers_copy

    repositories.branch_check(name)
    commit = repositories.branch_create(project.slug, name, start)
    pointers_copy(project=project, source=start, target=name)
    return commit


@transaction.atomic
def branch_delete(*, project: Project, name: str) -> None:
    if name == MAIN:
        raise ApplicationError("main cannot be deleted", code="protected_branch")
    repositories.branch_delete(project.slug, name)
    project.pointers.filter(environment=name).delete()
    MergeRequest.objects.filter(project=project, branch=name, status="open").update(status="closed")


def branch_update(*, project: Project, branch: str, resolutions: dict[str, str], actor: User) -> str:
    """Bring the newest `main` into a branch."""
    if branch == MAIN:
        raise ApplicationError("main is always up to date with itself", code="protected_branch")
    if any("<<<<<<<" in text or ">>>>>>>" in text for text in resolutions.values()):
        raise ApplicationError("Conflict markers are left in the text", code="conflict")
    cleaned = {path: str(file_format(path_check(path), text)) for path, text in resolutions.items()}
    merged = repositories.merge(
        project.slug,
        source=MAIN,
        target=branch,
        message=f"Update {branch} from main",
        author=actor.label,
        email=actor.email,
        resolutions=cleaned,
    )
    if merged.commit is None:
        paths = [{"code": "conflict", "detail": path, "attr": "resolutions"} for path in merged.conflicts]
        raise ApplicationError("Both sides changed the same lines", code="conflict", extra=paths)
    return merged.commit


def branch_merge(*, project: Project, branch: str, actor: User) -> str:
    """Merge a branch into `main`. Callers check the result first."""
    if branch == MAIN:
        raise ApplicationError("Publish a branch, not main", code="protected_branch")
    request = MergeRequest.objects.filter(project=project, branch=branch, status="open").first()
    title = request.title if request else f"Publish {branch}"
    message = f"{title}\n\n{request.description}".strip() if request else title
    merged = repositories.merge(
        project.slug, source=branch, target=MAIN, message=message, author=actor.label, email=actor.email
    )
    if merged.commit is None:
        paths = [{"code": "conflict", "detail": path, "attr": None} for path in merged.conflicts]
        raise ApplicationError("main has changed the same lines. Update the branch first", code="conflict", extra=paths)
    if request:
        request.status, request.merged_by, request.merged_commit = "merged", actor, merged.commit
        request.save()
    project_describe(project=project)
    return merged.commit


@transaction.atomic
def merge_request_set(*, project: Project, branch: str, title: str, description: str, actor: User) -> MergeRequest:
    if not repositories.branch_exists(project.slug, branch) or branch == MAIN:
        raise ApplicationError(f"No branch {branch}", code="unknown_ref")
    request, _ = MergeRequest.objects.update_or_create(
        project=project,
        branch=branch,
        status="open",
        defaults={"title": title, "description": description},
        create_defaults={"title": title, "description": description, "author": actor},
    )
    return request


def upload_create(*, project: Project, file: UploadedFile) -> str:
    """Store an uploaded data file for the built-in `project` connection."""
    name = Path(file.name or "").name
    if not SAFE_NAME.match(name):
        raise ApplicationError(f"{name!r} is not a valid file name", code="invalid_path")
    folder = data_folder(project) / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / name).open("wb") as target:
        for chunk in file.chunks():
            target.write(chunk)
    return name


def upload_delete(*, project: Project, name: str) -> None:
    file = data_folder(project) / "uploads" / Path(name).name
    if not file.exists():
        raise ApplicationError(f"No file {name}", code="unknown_file")
    file.unlink()
