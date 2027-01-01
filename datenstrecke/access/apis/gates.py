from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request


class GateMlflowApi(BaseApi):
    """Caddy asks before each request to the MLflow UI, which shows the experiments of every project."""

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [Scope.MODEL_READ]

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"allowed": True}).data
        return Response(data)


class GateTemporalApi(BaseApi):
    """Caddy asks before each request to the Temporal UI, which shows the workflows of every project."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"allowed": True}).data
        return Response(data)
