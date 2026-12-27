from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.commits import FileWrite, commit_create, path_check
from datenstrecke.registry.selectors import model_notebook_get
from datenstrecke.runs.models import CheckResult, Pointer, Snapshot
from datenstrecke.runs.services.pointers import pointer_move
from datenstrecke.users.models import User


def model_pointer_move(*, project: Project, environment: str, snapshot: Snapshot, actor: User) -> Pointer:
    """Promote a version or roll back to one. Scoring uses it from its next build on."""
    failed = CheckResult.objects.filter(
        project=project, node=snapshot.node, fingerprint=snapshot.fingerprint, environment=environment
    ).order_by("key", "-created_at")
    blocking = [check for check in failed.distinct("key") if check.blocks]
    if blocking:
        raise ApplicationError(
            f"This version failed a check in {environment}: {blocking[0].label}", code="checks_failed"
        )
    return pointer_move(project=project, environment=environment, snapshot=snapshot, actor=actor)


def model_notebook_create(*, project: Project, branch: str, node: str, fingerprint: str, name: str, actor: User) -> str:
    """The training code of a version as a notebook of the project. Returns its path."""
    path = path_check(f"notebooks/{name}.py")
    files = [FileWrite(path=path, content=model_notebook_get(project=project, node=node, fingerprint=fingerprint))]
    commit_create(project=project, branch=branch, message=f"Add the training code of {node}", files=files, actor=actor)
    return path
