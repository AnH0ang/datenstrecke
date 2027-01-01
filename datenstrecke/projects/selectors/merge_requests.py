from datenstrecke.projects.models import MergeRequest, Project


def merge_request_open(*, project: Project, branch: str) -> MergeRequest | None:
    """The one that says what a branch brings, until it is merged or closed."""
    requests = MergeRequest.objects.filter(project=project, branch=branch, status=MergeRequest.Status.OPEN)
    return requests.select_related("author").first()
