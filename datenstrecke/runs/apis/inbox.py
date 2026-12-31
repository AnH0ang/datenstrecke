from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.runs.selectors.inbox import inbox_list


class InboxListApi(BaseApi):
    """Approvals and reviews that wait for the caller, and what is broken in `prod`."""

    class OutputSerializer(serializers.Serializer):
        items = inline_serializer(
            many=True,
            fields={
                "kind": serializers.ChoiceField(
                    choices=["approval", "review", "changes", "run", "check"],
                    help_text="`review` is a branch to look at, and `changes` one of the caller that needs some",
                ),
                "project": serializers.CharField(),
                "environment": serializers.CharField(help_text="For a review, the branch"),
                "run": serializers.UUIDField(source="run.id", allow_null=True, default=None),
                "node": serializers.CharField(allow_blank=True),
                "text": serializers.CharField(allow_blank=True),
                "person": serializers.CharField(allow_blank=True, help_text="Who asked for a review or for changes"),
                "assignee": serializers.CharField(allow_blank=True, help_text="Who looks after a failure"),
                "mine": serializers.BooleanField(help_text="Whether it was given to the caller by name"),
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
