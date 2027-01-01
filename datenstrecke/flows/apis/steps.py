from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.projects import definition_get, project_get


class StepListApi(BaseApi):
    """The Python functions that a transform can run, read from their source text."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        steps = inline_serializer(
            many=True,
            fields={
                "function": serializers.CharField(),
                "file": serializers.CharField(),
                "line": serializers.IntegerField(),
                "description": serializers.CharField(allow_blank=True),
                "inputs": serializers.DictField(child=serializers.CharField(), help_text="Argument to what it takes"),
                "params": inline_serializer(
                    many=True,
                    fields={
                        "name": serializers.CharField(),
                        "type": serializers.CharField(),
                        "required": serializers.BooleanField(),
                        "default": serializers.JSONField(allow_null=True),
                    },
                ),
                "ports": serializers.DictField(
                    child=serializers.CharField(), help_text="Output port to the kind it gives"
                ),
                "trains": serializers.BooleanField(
                    help_text="Whether it fits an estimator for a train_python transform, and is no python step"
                ),
                "measures": serializers.BooleanField(
                    help_text="Whether it measures a model, as the metric of a transform, and is no python step"
                ),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        definition = definition_get(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer({"steps": definition.functions.values()}).data
        return Response(data)
