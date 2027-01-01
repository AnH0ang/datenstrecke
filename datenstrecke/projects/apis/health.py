from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.health import project_health


class HealthGetApi(BaseApi):
    """The last run of an environment, and how many checks fail and approvals wait in it. Warnings are not counted."""

    scope = Scope.RUN_READ

    class OutputSerializer(serializers.Serializer):
        last_run = inline_serializer(
            allow_null=True,
            fields={
                "id": serializers.UUIDField(),
                "status": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
                "finished_at": serializers.DateTimeField(allow_null=True),
                "trigger": serializers.CharField(),
            },
        )
        failing_checks = serializers.IntegerField()
        waiting = serializers.IntegerField()

    def get(self, request: Request, project: str) -> Response:
        health = project_health(project=project_get(slug=project), environment=self.env)
        data = self.OutputSerializer(health).data
        return Response(data)
