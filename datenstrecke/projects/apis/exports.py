from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.models import PROD
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.exports import project_export


class ProjectExportApi(BaseApi):
    """Everything of a project as a ZIP file: the repository, its files, what each environment holds, the models, and
    the history. Secrets are left out.

    It takes the scopes to change the project, to read its members, connections and log, and to download the rows of
    every environment.
    """

    scope = Scope.PROJECT_UPDATE
    audited = True
    responses = {(200, "application/zip"): OpenApiTypes.BINARY}

    def get(self, request: Request, project: str) -> StreamingHttpResponse:
        needed = [(scope, "") for scope in (Scope.MEMBER_READ, Scope.CONNECTION_READ, Scope.AUDIT_READ)]
        # `prod`, and every branch.
        needed += [(Scope.DATASET_EXPORT, environment) for environment in (PROD, "dev")]
        for scope, environment in needed:
            if not scope_granted(
                user=request.user, scope=scope, project=project, environment=environment, token=request.auth
            ):
                self.permission_denied(request, message=f"Missing scope {scope}")
        pieces = project_export(project=project_get(slug=project))
        response = StreamingHttpResponse(pieces, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{project}-{timezone.localdate()}.zip"'
        return response
