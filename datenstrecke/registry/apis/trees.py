from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.registry.services.questions import snapshot_ask


class ModelTreeGetApi(BaseApi):
    """One of the trees of a version. A model that is not made of trees has none."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        number = serializers.IntegerField(default=0, min_value=0, help_text="Counted from 0")
        depth = serializers.IntegerField(default=4, min_value=1, max_value=8)

    class OutputSerializer(serializers.Serializer):
        total = serializers.IntegerField(help_text="How many trees the model has")
        tree = inline_serializer(
            allow_null=True,
            fields={
                "number": serializers.IntegerField(),
                "unit": serializers.CharField(help_text="What the values are: a share, a value or a score"),
                "nodes": inline_serializer(
                    many=True,
                    fields={
                        "parent": serializers.IntegerField(allow_null=True, help_text="Its place in this list"),
                        "rule": serializers.CharField(allow_blank=True),
                        "rows": serializers.IntegerField(allow_null=True),
                        "value": serializers.FloatField(allow_null=True),
                        "label": serializers.CharField(allow_blank=True),
                        "leaf": serializers.BooleanField(),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        answer = snapshot_ask(
            project=found, environment=self.env, snapshot=snapshot, type="tree", **filters_serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)


class ModelTogetherGetApi(BaseApi):
    """What a version says when two features change at once, on average over some of its training data."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        first = serializers.CharField(trim_whitespace=False, help_text="The feature across")
        second = serializers.CharField(trim_whitespace=False, help_text="The feature up")

    class OutputSerializer(serializers.Serializer):
        features = serializers.ListField(child=serializers.CharField())
        values = serializers.ListField(
            child=serializers.ListField(child=serializers.JSONField()), help_text="What was tried of each feature"
        )
        average = serializers.DictField(
            child=serializers.ListField(child=serializers.ListField(child=serializers.FloatField())),
            help_text="By outcome: a list for each value of the second feature, with a number for each of the first",
        )

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        features = [filters_serializer.validated_data[name] for name in ("first", "second")]
        answer = snapshot_ask(
            project=found, environment=self.env, snapshot=snapshot, type="together", features=features
        )
        data = self.OutputSerializer(answer).data
        return Response(data)
