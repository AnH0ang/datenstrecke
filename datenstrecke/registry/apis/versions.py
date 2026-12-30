from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.cards import model_card_get
from datenstrecke.registry.selectors.versions import model_version_get, model_version_list
from datenstrecke.registry.services.pointers import model_pointer_move


class ModelGetApi(BaseApi):
    """Versions of a model with their metrics, evaluations and the environments that use them."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        card = inline_serializer(
            help_text="What people wrote about the model",
            fields={
                "purpose": serializers.CharField(allow_blank=True),
                "limitations": serializers.CharField(allow_blank=True),
                "contact": serializers.CharField(allow_blank=True),
                "editor": serializers.CharField(allow_blank=True),
                "updated_at": serializers.DateTimeField(allow_null=True),
            },
        )
        versions = inline_serializer(
            many=True,
            fields={
                "version": serializers.CharField(source="snapshot.manifest.model.version"),
                "run_id": serializers.CharField(source="snapshot.manifest.model.run_id"),
                "task": serializers.CharField(
                    source="snapshot.manifest.model.task",
                    help_text="classification, regression, forecasting, clustering or anomalies",
                ),
                "target": serializers.CharField(
                    source="snapshot.manifest.model.target",
                    allow_blank=True,
                    help_text="Empty for a clustering and for anomalies",
                ),
                "features": serializers.ListField(
                    child=serializers.CharField(), source="snapshot.manifest.model.features"
                ),
                "inputs": inline_serializer(
                    many=True,
                    help_text="What a form needs to know about each feature",
                    fields={
                        "name": serializers.CharField(),
                        "type": serializers.CharField(allow_blank=True),
                        "typical": serializers.JSONField(allow_null=True, help_text="The median or the usual text"),
                        "min": serializers.FloatField(allow_null=True),
                        "max": serializers.FloatField(allow_null=True),
                        "choices": serializers.ListField(child=serializers.CharField()),
                    },
                ),
                "classes": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="The names of the clusters for a clustering. Empty for a regression",
                ),
                "params": serializers.DictField(source="snapshot.manifest.model.params"),
                "trained_on": serializers.CharField(source="snapshot.manifest.model.trained_on"),
                "metrics": serializers.DictField(child=serializers.FloatField(), source="snapshot.metrics"),
                "importance": serializers.ListField(
                    child=serializers.ListField(child=serializers.JSONField()),
                    help_text="Pairs of a feature and its weight",
                ),
                "estimators": serializers.ListField(
                    child=serializers.CharField(), help_text="Import paths. Several for an ensemble"
                ),
                "minimized": serializers.ListField(
                    child=serializers.CharField(), help_text="The metrics of which less is better"
                ),
                "learning": inline_serializer(
                    many=True,
                    help_text="The metrics after a part of the rows, when a learning curve was asked for",
                    fields={
                        "rows": serializers.IntegerField(),
                        "learned": serializers.DictField(child=serializers.FloatField()),
                        "measured": serializers.DictField(child=serializers.FloatField()),
                    },
                ),
                "trees": serializers.IntegerField(help_text="How many trees the model has"),
                "warnings": inline_serializer(
                    many=True,
                    fields={"code": serializers.CharField(), "message": serializers.CharField()},
                ),
                "note": serializers.CharField(source="text", allow_blank=True),
                "tags": serializers.ListField(child=serializers.CharField()),
                "lock": serializers.CharField(),
                "snapshot": inline_serializer(
                    fields={
                        "fingerprint": serializers.CharField(),
                        "kind": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "size": serializers.IntegerField(),
                        "commit": serializers.CharField(allow_blank=True),
                        "environment": serializers.CharField(),
                        "run": serializers.UUIDField(source="run_id", allow_null=True),
                        "built_at": serializers.DateTimeField(),
                        "duration": serializers.FloatField(),
                    }
                ),
                "environments": serializers.ListField(child=serializers.CharField()),
                "checks": inline_serializer(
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
                ),
                "evaluations": inline_serializer(
                    many=True,
                    fields={
                        "node": serializers.CharField(),
                        "fingerprint": serializers.CharField(),
                        "built_at": serializers.DateTimeField(),
                        "metrics": serializers.DictField(child=serializers.FloatField()),
                        "minimized": serializers.ListField(
                            child=serializers.CharField(), help_text="The metrics of which less is better"
                        ),
                        "recorded": serializers.BooleanField(
                            help_text="It measured what had been said before the truth was known, not held-out rows"
                        ),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        found = project_get(slug=project)
        card = model_card_get(project=found, node=node)
        versions = model_version_list(project=found, node=node)
        data = self.OutputSerializer({"node": node, "card": card, "versions": versions}).data
        return Response(data)


class ModelPointerMoveApi(BaseApi):
    """Make a version the current one in an environment, forward or back."""

    scope = Scope.MODEL_PROMOTE

    class InputSerializer(serializers.Serializer):
        fingerprint = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        environment = serializers.CharField()
        fingerprint = serializers.CharField()

    def post(self, request: Request, project: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, **serializer.validated_data)
        pointer = model_pointer_move(project=found, environment=self.env, snapshot=snapshot, actor=request.user)
        data = self.OutputSerializer(pointer).data
        return Response(data)
