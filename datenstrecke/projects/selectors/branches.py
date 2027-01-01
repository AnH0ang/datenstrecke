from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project


def branch_get(*, project: Project, branch: str) -> repositories.Branch:
    """A branch that can be reviewed and published. `main` is none, because that is where the others go."""
    if branch == MAIN:
        raise ApplicationError(_("No branch {name}"), code="unknown_ref", values={"name": branch})
    return repositories.branch_get(project.folder, branch)
