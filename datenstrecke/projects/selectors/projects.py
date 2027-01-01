from django.conf import settings

from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.flow import MANIFEST, Manifest
from datenstrecke.flows.loading import project_load
from datenstrecke.flows.project import Project as Definition
from datenstrecke.projects import repositories
from datenstrecke.projects.models import PROD, Project, branch_of


def project_get(*, slug: str) -> Project:
    return get_object(Project, slug=slug)


def environment_commit(*, project: Project, environment: str) -> str:
    return repositories.commit_get(project.folder, branch_of(environment)).id


def manifest_get(*, project: Project, ref: str) -> Manifest | None:
    """Only the manifest, which is much faster to read than the whole project. None when it is missing or broken."""
    try:
        text, _ = repositories.file_read(project.folder, ref, MANIFEST)
    except ApplicationError:
        return None
    return project_load({MANIFEST: text}).manifest


def definition_get(*, project: Project, ref: str) -> Definition:
    """The parsed project at a branch or commit. Parsing runs no project code."""
    return project_load(repositories.files_read(project.folder, ref))


def page_link(*, project: Project, page: str) -> str:
    """A page of a project in the Studio. Empty when the installation has no known address."""
    return f"{settings.STUDIO_URL}/projects/{project.slug}/{page}" if settings.STUDIO_URL else ""


def changes_link(*, project: Project, branch: str) -> str:
    """The page of a branch, where it is reviewed and published."""
    return page_link(project=project, page=f"changes?env={branch}")


def run_link(*, project: Project, run: str) -> str:
    """The page of a run in `prod`."""
    return page_link(project=project, page=f"runs/{run}?env={PROD}")
