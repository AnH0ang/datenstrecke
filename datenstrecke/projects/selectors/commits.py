from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors.files import path_is_code


def commit_list(*, project: Project, ref: str) -> list[repositories.Commit]:
    return repositories.commit_list(project.slug, ref)


def commit_has_code(*, project: Project, commit: str) -> bool:
    """Whether undoing a commit changes code."""
    return any(path_is_code(path) for path in repositories.commit_paths(project.slug, commit))
