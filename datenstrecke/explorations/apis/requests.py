from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.services import request_try
from datenstrecke.projects.selectors.projects import project_get


class RequestTryApi(BaseApi):
    """Send one request to a web service through its connection, and see the answer as it came.

    It helps to find out where the rows are. A secret that the service repeats is blanked out. A POST can change
    something in the service, so it takes the scopes of a build as well.
    """

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        request = serializers.DictField(help_text="As in a dataset, such as path, params, body, rows and pages")
        format = serializers.CharField(allow_null=True, default=None, help_text="Told by the answer when omitted")
        options = serializers.DictField(default=dict)

    class OutputSerializer(serializers.Serializer):
        address = serializers.CharField()
        status = serializers.IntegerField()
        reason = serializers.CharField(allow_blank=True)
        seconds = serializers.FloatField()
        size = serializers.IntegerField(help_text="Bytes")
        text = serializers.CharField(allow_blank=True, help_text="The answer. JSON is indented, with shortened lists")
        lists = inline_serializer(
            many=True,
            fields={"path": serializers.CharField(allow_blank=True), "rows": serializers.IntegerField()},
            help_text="The lists in a JSON answer, where the rows can be",
        )
        rows = serializers.IntegerField(allow_null=True, help_text="Rows that were found. null after an error")
        columns = inline_serializer(
            many=True, fields={"name": serializers.CharField(), "type": serializers.CharField()}
        )
        next = serializers.CharField(allow_blank=True, help_text="How the next page would be asked for")
        error = serializers.CharField(allow_blank=True, help_text="Why the answer cannot be read like this")

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        asked = serializer.validated_data["request"]
        if asked.get("method", "GET") != "GET":
            path = str(asked.get("path", "")).partition("?")[0]
            self.audit_target = f"{name}: {asked['method']} {''.join(filter(str.isprintable, path))}".rstrip()
            for scope in (Scope.FLOW_RUN, Scope.CONNECTION_USE):
                if not scope_granted(
                    user=request.user, scope=scope, project=project, environment=self.env, token=request.auth
                ):
                    self.permission_denied(request, message=f"Missing scope {scope}")
        answer = request_try(
            project=project_get(slug=project), environment=self.env, connection=name, **serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)
