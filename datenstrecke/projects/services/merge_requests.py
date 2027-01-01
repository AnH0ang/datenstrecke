from django.db import transaction

from datenstrecke.projects.models import MergeRequest, Project
from datenstrecke.projects.selectors.branches import branch_get
from datenstrecke.projects.selectors.merge_requests import merge_request_open
from datenstrecke.users.models import User


@transaction.atomic
def merge_request_set(*, project: Project, branch: str, title: str, description: str, actor: User) -> MergeRequest:
    # There is none for a branch that does not exist, and none for `main`.
    branch_get(project=project, branch=branch)
    opened = merge_request_open(project=project, branch=branch)
    request = opened or MergeRequest(project=project, branch=branch, author=actor)
    request.title, request.description = title, description
    request.full_clean()
    request.save()
    return request
