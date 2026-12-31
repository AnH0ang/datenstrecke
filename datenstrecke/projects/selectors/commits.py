from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors.files import code_is_new, path_is_code


def commit_list(*, project: Project, ref: str) -> list[repositories.Commit]:
    return repositories.commit_list(project.folder, ref)


def commit_has_code(*, project: Project, commit: str) -> bool:
    """Whether undoing a commit changes a file of code, or brings back other code in a flow."""
    undone = repositories.commit_undone(project.folder, commit)
    return any(path_is_code(path) for path in undone) or code_is_new(project=project, refs=[commit], files=undone)
