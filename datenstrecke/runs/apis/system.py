from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.runs.selectors.system import system_get


class SystemGetApi(BaseApi):
    """The version of the installation, where it stores snapshots, and how many snapshots and runs it holds."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        version = serializers.CharField()
        store = serializers.CharField()
        snapshots = serializers.IntegerField()
        bytes = serializers.IntegerField()
        runs = serializers.IntegerField()

    def get(self, request: Request) -> Response:
        system = system_get()
        data = self.OutputSerializer(system).data
        return Response(data)
