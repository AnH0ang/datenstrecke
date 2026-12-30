from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.runs.selectors.system import system_get


class SystemGetApi(BaseApi):
    """The version of the installation, where it stores snapshots, and how many snapshots and runs it holds."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        version = serializers.CharField()
        release = inline_serializer(
            allow_null=True,
            fields={
                "version": serializers.CharField(help_text="A newer release than the one that runs here"),
                "notes": serializers.CharField(help_text="The address of the page that says what is new in it"),
                "guide": serializers.CharField(help_text="The address of the page that says how to update"),
            },
        )
        store = serializers.CharField()
        snapshots = serializers.IntegerField()
        bytes = serializers.IntegerField()
        runs = serializers.IntegerField()

    def get(self, request: Request) -> Response:
        system = system_get()
        data = self.OutputSerializer(system).data
        return Response(data)
