from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.merge_requests import merge_request_set


class MergeRequestSetApi(BaseApi):
    """Open a merge request for a branch, or change the open one. Its text becomes the message of the merge."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        title = serializers.CharField(max_length=200)
        description = serializers.CharField(allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        title = serializers.CharField()
        description = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        merge_request = merge_request_set(
            project=project_get(slug=project), actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer(merge_request).data
        return Response(data)
