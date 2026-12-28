from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.training import model_notebook_get, model_training_get
from datenstrecke.registry.services.notebooks import model_notebook_create


class ModelTrainingGetApi(BaseApi):
    """What a version was chosen from, what the search tried, how it did on each part of the rows, and for one that
    learned without a target, what it found in them."""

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
        clusters = inline_serializer(
            allow_null=True,
            help_text="Of a clustering",
            fields={
                "clusters": inline_serializer(
                    many=True,
                    help_text="The largest one first",
                    fields={
                        "name": serializers.CharField(),
                        "rows": serializers.IntegerField(),
                        "silhouette": serializers.FloatField(
                            help_text="From -1 to 1. Near 1, its rows are much closer to each other than to the others"
                        ),
                        "silhouettes": serializers.ListField(
                            child=serializers.FloatField(), help_text="Of some rows, the best first"
                        ),
                    },
                ),
                "traits": inline_serializer(
                    many=True,
                    help_text="What sets the clusters apart, the strongest first. Each list has a value per cluster",
                    fields={
                        "feature": serializers.CharField(),
                        "value": serializers.CharField(allow_blank=True, help_text="Of a category"),
                        "kind": serializers.ChoiceField(
                            choices=["number", "share", "date"],
                            help_text="An average, the share of the rows with the value, or days since 1970",
                        ),
                        "inside": serializers.ListField(child=serializers.FloatField(allow_null=True)),
                        "outside": serializers.ListField(
                            child=serializers.FloatField(allow_null=True), help_text="In all other clusters together"
                        ),
                        "apart": serializers.ListField(
                            child=serializers.FloatField(), help_text="The distance in standard deviations"
                        ),
                    },
                ),
                "picture": inline_serializer(
                    help_text="Rows on a flat map on which similar ones are close to each other",
                    fields={
                        "points": serializers.ListField(
                            child=serializers.ListField(child=serializers.FloatField()),
                            help_text="Two places and the number of the cluster, from 0 on",
                        ),
                        "kept": serializers.FloatField(
                            help_text="The share of the differences between the rows that the map shows"
                        ),
                    },
                ),
            },
        )
        anomalies = inline_serializer(
            allow_null=True,
            help_text="Of a model that finds anomalies",
            fields={
                "rows": serializers.IntegerField(help_text="How many are marked"),
                "limit": serializers.FloatField(help_text="Rows with a higher score are marked"),
                "edges": serializers.ListField(child=serializers.FloatField()),
                "counts": serializers.ListField(
                    child=serializers.IntegerField(), help_text="How many rows have a score between two edges"
                ),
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
