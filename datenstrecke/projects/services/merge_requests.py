from django.db import transaction

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, MergeRequest, Project
from datenstrecke.users.models import User


@transaction.atomic
def merge_request_set(*, project: Project, branch: str, title: str, description: str, actor: User) -> MergeRequest:
    if not repositories.branch_exists(project.slug, branch) or branch == MAIN:
        raise ApplicationError(f"No branch {branch}", code="unknown_ref")
    request, _ = MergeRequest.objects.update_or_create(
        project=project,
        branch=branch,
        status="open",
        defaults={"title": title, "description": description},
        create_defaults={"title": title, "description": description, "author": actor},
    )
    return request
