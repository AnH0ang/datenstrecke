from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors import (
    model_notebook_get,
    model_training_get,
    model_version_get,
    model_version_list,
)
from datenstrecke.registry.services import model_notebook_create, model_pointer_move


class ModelGetApi(BaseApi):
    """Versions of a model with their metrics, evaluations and the environments that use them."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        versions = inline_serializer(
            many=True,
            fields={
                "version": serializers.CharField(source="snapshot.manifest.model.version"),
                "run_id": serializers.CharField(source="snapshot.manifest.model.run_id"),
                "task": serializers.CharField(source="snapshot.manifest.model.task"),
                "target": serializers.CharField(source="snapshot.manifest.model.target"),
                "features": serializers.ListField(
                    child=serializers.CharField(), source="snapshot.manifest.model.features"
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
                        "report": serializers.JSONField(source="manifest.report", allow_null=True),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        data = self.OutputSerializer(
            {"node": node, "versions": model_version_list(project=project_get(slug=project), node=node)}
        ).data
        return Response(data)


class ModelTrainingGetApi(BaseApi):
    """What a version was chosen from, what the search tried, and how it did on each part of the rows."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        fingerprint = serializers.CharField(help_text="Of the snapshot of the version")

    class OutputSerializer(serializers.Serializer):
        metric = serializers.CharField(allow_blank=True, help_text="The one that decided")
        minimize = serializers.BooleanField(help_text="Whether less of it is better")
        folds = serializers.ListField(
            child=serializers.DictField(child=serializers.FloatField()),
            help_text="The metrics on each part that was held out",
        )
        leaderboard = inline_serializer(
            many=True,
            help_text="The candidates, the best one first",
            fields={
                "name": serializers.CharField(),
                "ensemble": serializers.CharField(allow_null=True),
                "members": inline_serializer(
                    many=True,
                    fields={
                        "name": serializers.CharField(),
                        "estimator": serializers.CharField(),
                        "params": serializers.DictField(),
                    },
                ),
                "metrics": serializers.DictField(child=serializers.FloatField()),
                "folds": serializers.ListField(child=serializers.DictField(child=serializers.FloatField())),
                "trials": serializers.IntegerField(),
                "seconds": serializers.FloatField(),
            },
        )
        trials = inline_serializer(
            many=True,
            help_text="What the search tried, in its order",
            fields={
                "candidate": serializers.CharField(allow_blank=True),
                "params": serializers.DictField(),
                "value": serializers.FloatField(),
            },
        )
        classes = inline_serializer(
            many=True,
            help_text="How well each class is found",
            fields={
                "label": serializers.CharField(),
                "precision": serializers.FloatField(),
                "recall": serializers.FloatField(),
                "f1": serializers.FloatField(),
                "rows": serializers.IntegerField(),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        training = model_training_get(project=project_get(slug=project), node=node, **filters_serializer.validated_data)
        data = self.OutputSerializer(training).data
        return Response(data)


class ModelCodeGetApi(BaseApi):
    """The training code of a version, as the text of a marimo notebook."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        fingerprint = serializers.CharField(help_text="Of the snapshot of the version")

    class OutputSerializer(serializers.Serializer):
        code = serializers.CharField()

    def get(self, request: Request, project: str, node: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        code = model_notebook_get(project=project_get(slug=project), node=node, **filters_serializer.validated_data)
        data = self.OutputSerializer({"code": code}).data
        return Response(data)


class ModelNotebookCreateApi(BaseApi):
    """Commit the training code of a version to a branch, as a notebook."""

    scope = Scope.CODE_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        name = serializers.RegexField(r"^[a-z][a-z0-9_]*$", max_length=64)
        fingerprint = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()

    def post(self, request: Request, project: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        path = model_notebook_create(
            project=project_get(slug=project), node=node, actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer({"path": path}).data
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
