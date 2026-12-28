from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.checks import check_history, check_proposals
from datenstrecke.runs.selectors.nodes import node_state_list


class CheckListApi(BaseApi):
    """The current result of every check, and the results of the last days."""

    scope = Scope.DATASET_READ

    class FilterSerializer(serializers.Serializer):
        days = serializers.IntegerField(
            default=30, min_value=1, max_value=365, help_text="How far back the history goes"
        )

    class OutputSerializer(serializers.Serializer):
        current = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "index": serializers.IntegerField(),
                "type": serializers.CharField(),
                "label": serializers.CharField(),
                "severity": serializers.ChoiceField(choices=["error", "warn"]),
                "status": serializers.ChoiceField(choices=["passed", "failed", "waiting"]),
                "detail": serializers.CharField(allow_blank=True),
                "value": serializers.FloatField(allow_null=True),
                "fingerprint": serializers.CharField(),
                "run": serializers.UUIDField(source="run_id", allow_null=True),
                "created_at": serializers.DateTimeField(),
            },
        )
        history = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "index": serializers.IntegerField(),
                "type": serializers.CharField(),
                "label": serializers.CharField(),
                "severity": serializers.ChoiceField(choices=["error", "warn"]),
                "status": serializers.ChoiceField(choices=["passed", "failed", "waiting"]),
                "detail": serializers.CharField(allow_blank=True),
                "value": serializers.FloatField(allow_null=True),
                "bounds": inline_serializer(
                    help_text="What the value was compared with. Beyond the bounds that warn, a check only warns",
                    fields={
                        "min": serializers.FloatField(allow_null=True),
                        "max": serializers.FloatField(allow_null=True),
                        "warn_min": serializers.FloatField(allow_null=True),
                        "warn_max": serializers.FloatField(allow_null=True),
                    },
                ),
                "fingerprint": serializers.CharField(),
                "run": serializers.UUIDField(source="run_id", allow_null=True),
                "created_at": serializers.DateTimeField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        states = node_state_list(project=found, environment=self.env)
        history = check_history(project=found, environment=self.env, **filters_serializer.validated_data)
        data = self.OutputSerializer(
            {"current": [check for state in states for check in state.checks], "history": history}
        ).data
        return Response(data)


class CheckProposalListApi(BaseApi):
    """Checks that the current snapshot of a dataset passes already, each with what was found in its rows."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        proposals = inline_serializer(
            many=True,
            fields={
                "title": serializers.CharField(),
                "reason": serializers.CharField(),
                "check": serializers.DictField(help_text="As it stands in the definition of a dataset"),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        proposals = check_proposals(project=project_get(slug=project), environment=self.env, node=node)
        data = self.OutputSerializer({"proposals": proposals}).data
        return Response(data)
