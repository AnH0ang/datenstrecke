from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import organization_creatable
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.models import PROD
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.copies import project_copy


class ProjectCopyApi(BaseApi):
    """Create a project from the files and the history of another one. The caller becomes its administrator.

    It takes the scope to create projects, and `flow:read` and `connection:read` in the project that is copied. The
    caller can read everything in the copy, so taking the data along needs `dataset:export` in `prod` as well.
    """

    scope = Scope.PROJECT_CREATE

    class InputSerializer(serializers.Serializer):
        slug = serializers.RegexField(r"^[a-z][a-z0-9_-]*$", max_length=64)
        description = serializers.CharField(max_length=500, allow_blank=True, default="")
        data = serializers.BooleanField(
            default=False, help_text="Whether to copy the uploaded files and the folders of `local` connections"
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField(source="project.id")
        slug = serializers.CharField(source="project.slug")
        description = serializers.CharField(source="project.description")
        without_secrets = serializers.ListField(
            child=serializers.CharField(), help_text="Connections that need their secrets again"
        )
        paused = serializers.ListField(child=serializers.CharField(), help_text="Triggers that wait to be resumed")
        not_shared = serializers.ListField(
            child=serializers.CharField(),
            help_text="Datasets of other projects, as `PROJECT/DATASET`, that are shared with the original by its name",
        )
        refused = serializers.ListField(
            child=serializers.CharField(),
            help_text="Connections that lead to a shared one, which an administrator has to let the copy use",
        )

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [Scope.FLOW_READ, Scope.CONNECTION_READ]

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        # A role in the project that is copied says nothing about creating one.
        source, caller = project_get(slug=project), {"user": request.user, "token": request.auth}
        # Next to the original, or else wherever the caller may.
        place = organization_creatable(**caller, slug=source.organization.slug) or organization_creatable(**caller)
        if place is None:
            self.permission_denied(request, message=f"Missing scope {self.scope}")
        export = Scope.DATASET_EXPORT
        if values["data"] and not scope_granted(**caller, scope=export, project=project, environment=PROD):
            self.permission_denied(request, message=f"Missing scope {export}")
        copied = project_copy(source=source, actor=request.user, organization=place, **values)
        data = self.OutputSerializer(copied).data
        return Response(data)
