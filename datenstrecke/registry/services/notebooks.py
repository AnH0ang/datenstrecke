from datenstrecke.projects.models import Project
from datenstrecke.projects.services.commits import FileWrite, commit_create, path_check
from datenstrecke.registry.selectors.training import model_notebook_get
from datenstrecke.users.models import User


def model_notebook_create(*, project: Project, branch: str, node: str, fingerprint: str, name: str, actor: User) -> str:
    """The training code of a version as a notebook of the project. Returns its path."""
    path = path_check(f"notebooks/{name}.py")
    files = [FileWrite(path=path, content=model_notebook_get(project=project, node=node, fingerprint=fingerprint))]
    commit_create(project=project, branch=branch, message=f"Add the training code of {node}", files=files, actor=actor)
    return path
