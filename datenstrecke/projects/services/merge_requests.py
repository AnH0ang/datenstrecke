from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, MergeRequest, Project
from datenstrecke.users.models import User


@transaction.atomic
def merge_request_set(*, project: Project, branch: str, title: str, description: str, actor: User) -> MergeRequest:
    if not repositories.branch_exists(project.folder, branch) or branch == MAIN:
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    opened = MergeRequest.objects.filter(project=project, branch=branch, status=MergeRequest.Status.OPEN).first()
    request = opened or MergeRequest(project=project, branch=branch, author=actor)
    request.title, request.description = title, description
    request.full_clean()
    request.save()
    return request
