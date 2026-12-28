from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.flow import MANIFEST, Manifest
from datenstrecke.engine.loading import project_load
from datenstrecke.engine.project import Project as Definition
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project, branch_of


def project_get(*, slug: str) -> Project:
    return get_object(Project, slug=slug)


def environment_commit(*, project: Project, environment: str) -> str:
    return repositories.commit_get(project.slug, branch_of(environment)).id


def manifest_get(*, project: Project, ref: str) -> Manifest | None:
    """Only the manifest, which is much faster to read than the whole project. None when it is missing or broken."""
    try:
        text, _ = repositories.file_read(project.slug, ref, MANIFEST)
    except ApplicationError:
        return None
    return project_load({MANIFEST: text}).manifest


def definition_get(*, project: Project, ref: str) -> Definition:
    """The parsed project at a branch or commit. Parsing runs no project code."""
    return project_load(repositories.files_read(project.slug, ref))
