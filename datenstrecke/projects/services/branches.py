from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, MergeRequest, Project
from datenstrecke.projects.selectors.merge_requests import merge_request_open
from datenstrecke.projects.services.commits import file_format, path_check
from datenstrecke.projects.services.projects import project_describe
from datenstrecke.projects.services.remotes import remote_sync_start
from datenstrecke.runs.services.pointers import pointers_copy
from datenstrecke.users.models import User


@transaction.atomic
def branch_create(*, project: Project, name: str, start: str = MAIN) -> str:
    """A branch with its own environment. It starts with the pointers of the environment it comes from."""
    repositories.branch_check(name)
    commit = repositories.branch_create(project.folder, name, start)
    pointers_copy(project=project, source=start, target=name)
    remote_sync_start(project=project)
    return commit


@transaction.atomic
def branch_take(*, project: Project, name: str, commit: str) -> None:
    """A branch that somebody has made on the git host. Its environment starts as one from `main` does."""
    repositories.branch_check(name)
    repositories.branch_create(project.folder, name, commit)
    pointers_copy(project=project, source=MAIN, target=name)


@transaction.atomic
def branch_delete(*, project: Project, name: str) -> None:
    if name == MAIN:
        raise ApplicationError(_("main cannot be deleted"), code="protected_branch")
    repositories.branch_delete(project.folder, name)
    project.pointers.filter(environment=name).delete()
    project.review_requests.filter(branch=name).delete()
    MergeRequest.objects.filter(project=project, branch=name, status=MergeRequest.Status.OPEN).update(
        status=MergeRequest.Status.CLOSED
    )
    # Another branch with this name starts without knowing what was usual here.
    store = store_open(project.folder)
    transaction.on_commit(lambda: store.delete(store.history_folder(name)))
    remote_sync_start(project=project)


def source_ref(*, branch: str, source: str) -> str:
    """What `source` stands for: `main`, the same branch on the git host (`remote`), or `main` there."""
    return {
        "main": MAIN,
        "remote": f"{repositories.INCOMING}{branch}",
        "remote-main": f"{repositories.INCOMING}{MAIN}",
    }[source]


def branch_update(
    *, project: Project, branch: str, resolutions: dict[str, str], actor: User, source: str = "main"
) -> str:
    """Bring the newest `main` into a branch, or what the git host has."""
    if branch == MAIN:
        raise ApplicationError(_("main is always up to date with itself"), code="protected_branch")
    if any("<<<<<<<" in text or ">>>>>>>" in text for text in resolutions.values()):
        raise ApplicationError(_("Conflict markers are left in the text"), code="conflict")
    cleaned = {path: str(file_format(path=path_check(path), content=text)) for path, text in resolutions.items()}
    merged = repositories.merge(
        project.folder,
        source=source_ref(branch=branch, source=source),
        target=branch,
        message=f"Update {branch} from {'main' if source == 'main' else 'the git host'}",
        author=actor.label,
        email=actor.email,
        person=actor.token_maker,
        resolutions=cleaned,
    )
    if merged.commit is None:
        paths = [{"code": "conflict", "detail": path, "attr": "resolutions"} for path in merged.conflicts]
        raise ApplicationError(_("Both sides changed the same lines"), code="conflict", extra=paths)
    remote_sync_start(project=project)
    return merged.commit


def branch_merge(*, project: Project, branch: str, commit: str, actor: User) -> str:
    """Merge a commit of a branch into `main`: the one that the caller has checked, also if there is a newer one now."""
    if branch == MAIN:
        raise ApplicationError(_("Publish a branch, not main"), code="protected_branch")
    request = merge_request_open(project=project, branch=branch)
    title = request.title if request else f"Publish {branch}"
    message = f"{title}\n\n{request.description}".strip() if request else title
    merged = repositories.merge(
        project.folder,
        source=commit,
        target=MAIN,
        message=message,
        author=actor.label,
        email=actor.email,
        person=actor.token_maker,
    )
    if merged.commit is None:
        paths = [{"code": "conflict", "detail": path, "attr": None} for path in merged.conflicts]
        raise ApplicationError(
            _("main has changed the same lines. Update the branch first"), code="conflict", extra=paths
        )
    if request:
        data = {"status": MergeRequest.Status.MERGED, "merged_by": actor, "merged_commit": merged.commit}
        model_update(instance=request, fields=["status", "merged_by", "merged_commit"], data=data)
    project.review_requests.filter(branch=branch).delete()
    project_describe(project=project)
    return merged.commit
