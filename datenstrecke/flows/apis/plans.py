from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.services.plans import plan_create
from datenstrecke.projects.selectors.projects import project_get


class PlanCreateApi(BaseApi):
    """Plan a build without running it."""

    scope = Scope.RUN_READ
    audited = False

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(
            default="", allow_blank=True, help_text="Branch or commit. That of env when omitted"
        )

    class InputSerializer(serializers.Serializer):
        targets = serializers.ListField(child=serializers.CharField(), default=list)
        force = serializers.BooleanField(default=False)
        params = serializers.DictField(default=dict)
        run_date = serializers.DateField(allow_null=True, default=None)

    class OutputSerializer(serializers.Serializer):
        environment = serializers.CharField()
        run_date = serializers.DateField()
        params = serializers.DictField()
        targets = serializers.ListField(child=serializers.CharField())
        steps = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(help_text="A transform, or a dataset that is read from its connection"),
                "type": serializers.CharField(),
                "outputs": serializers.ListField(child=serializers.CharField(), help_text="The datasets of the step"),
                "action": serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"]),
                "reason": serializers.CharField(),
                "fingerprint": serializers.CharField(),
                "needs": serializers.ListField(child=serializers.CharField()),
                "settled": serializers.BooleanField(),
                "pool": serializers.CharField(),
                "usual_duration": serializers.FloatField(allow_null=True),
                "found_in": serializers.CharField(
                    allow_blank=True, help_text="The environment that has the snapshot which is reused"
                ),
            },
        )

    def post(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        plan = plan_create(
            project=project_get(slug=project),
            environment=self.env,
            **filters_serializer.validated_data,
            **serializer.validated_data,
        )
        data = self.OutputSerializer(plan).data
        return Response(data)
