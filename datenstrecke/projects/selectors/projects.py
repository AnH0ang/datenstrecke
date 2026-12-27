from django.shortcuts import get_object_or_404

from datenstrecke.engine.loading import project_load
from datenstrecke.engine.project import Project as Definition
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project, branch_of


def project_get(*, slug: str) -> Project:
    return get_object_or_404(Project, slug=slug)


def environment_commit(*, project: Project, environment: str) -> str:
    return repositories.commit_get(project.slug, branch_of(environment)).id


def definition_get(*, project: Project, ref: str) -> Definition:
    """The parsed project at a branch or commit. Parsing runs no project code."""
    return project_load(repositories.files_read(project.slug, ref))
