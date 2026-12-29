from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.runs.selectors.inbox import inbox_list


class InboxListApi(BaseApi):
    """Approvals that wait for the caller, and what is broken in `prod`."""

    class OutputSerializer(serializers.Serializer):
        items = inline_serializer(
            many=True,
            fields={
                "kind": serializers.ChoiceField(choices=["approval", "run", "check"]),
                "project": serializers.CharField(),
                "environment": serializers.CharField(),
                "run": serializers.UUIDField(source="run.id"),
                "node": serializers.CharField(allow_blank=True),
                "text": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
                "can_decide": serializers.BooleanField(),
                "needs_other": serializers.BooleanField(
                    help_text="The project wants somebody to decide who did not start the run"
                ),
                "refusal": serializers.CharField(
                    allow_blank=True, help_text="If somebody else has to decide: why the caller may not"
                ),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"items": inbox_list(user=request.user)}).data
        return Response(data)
