from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.selectors.remotes import remote_get
from datenstrecke.projects.services.remotes import remote_sync_now


class RemoteGetApi(BaseApi):
    """What keeps the branches here and on the git host from being the same."""

    scope = Scope.PROJECT_READ

    class OutputSerializer(serializers.Serializer):
        checks = serializers.BooleanField(help_text="Whether the git host gets the result of the check of each branch")
        problems = inline_serializer(
            many=True,
            fields={"branch": serializers.CharField(source="name"), "problem": serializers.CharField(source="text")},
        )

    def get(self, request: Request, project: str) -> Response:
        data = self.OutputSerializer(remote_get(project=project_get(slug=project))).data
        return Response(data)


class ProjectSyncApi(BaseApi):
    """Bring the branches here and on the connected git host together, and try again what did not work before."""

    scope = Scope.PROJECT_UPDATE

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        slug = serializers.CharField()
        description = serializers.CharField()
        remote_url = serializers.CharField()
        remote_kind = serializers.CharField(help_text="Empty if the address says it")
        remote_pull = serializers.BooleanField(help_text="Whether commits of the git host come here as well")
        remote_synced_at = serializers.DateTimeField(allow_null=True)
        remote_error = serializers.CharField()
        keep_snapshots = serializers.IntegerField()
        keep_days = serializers.IntegerField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        remote_sync_now(project=found)
        data = self.OutputSerializer(found).data
        return Response(data)
