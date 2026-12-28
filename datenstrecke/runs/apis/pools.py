from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.runs.models import Pool
from datenstrecke.runs.selectors.pools import pool_list
from datenstrecke.runs.services.pools import pool_delete, pool_set


class PoolListApi(BaseApi):
    """Pools with their workers. Every form with a pool field needs the names."""

    class OutputSerializer(serializers.Serializer):
        pools = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "description": serializers.CharField(allow_blank=True),
                "reachable": serializers.BooleanField(),
                "workers": inline_serializer(
                    many=True,
                    fields={
                        "identity": serializers.CharField(),
                        "seen_at": serializers.CharField(),
                    },
                ),
                "running": serializers.IntegerField(),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"pools": pool_list()}).data
        return Response(data)


class PoolSetApi(BaseApi):
    """Add a pool, or change the description of one. The workers that serve it are started separately."""

    scope = Scope.POOL_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        description = serializers.CharField(allow_blank=True)

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        pool = pool_set(**serializer.validated_data)
        data = self.OutputSerializer(pool).data
        return Response(data)


class PoolDeleteApi(BaseApi):
    """Take a pool off the list, which stops none of its workers. The two built-in pools cannot be deleted."""

    scope = Scope.POOL_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, pool: str) -> Response:
        pool_delete(pool=get_object(Pool, id=pool))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
