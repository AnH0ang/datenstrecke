from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.training import model_notebook_get, model_training_get
from datenstrecke.registry.services.notebooks import model_notebook_create


class ModelTrainingGetApi(BaseApi):
    """What a version was chosen from, what the search tried and how it did on each part of the rows.

    One that learned without a target also says what it found in them, and one that forecasts how its backtests went.
    """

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

        forecast = inline_serializer(
            allow_null=True,
            help_text="Of a model that says how series go on",
            fields={
                "time": serializers.CharField(help_text="The column with the date"),
                "series": serializers.ListField(
                    child=serializers.CharField(), help_text="The columns that tell the series apart"
                ),
                "every": serializers.CharField(help_text="How far the steps are apart, such as day"),
                "horizon": serializers.IntegerField(help_text="How many steps are forecast"),
                "gap": serializers.IntegerField(help_text="How many steps before them are left out"),
                "season": serializers.IntegerField(help_text="After how many steps values are alike"),
                "known": serializers.ListField(
                    child=serializers.CharField(), help_text="The columns whose coming values can be planned"
                ),
                "level": serializers.FloatField(
                    allow_null=True, help_text="The share of the cases that lie between low and high"
                ),
                "count": serializers.IntegerField(help_text="How many series there are"),
                "missing": serializers.FloatField(help_text="The share of the steps that had no value"),
                "windows": inline_serializer(
                    many=True,
                    help_text="The backtests, the oldest one first",
                    fields={
                        "start": serializers.CharField(),
                        "end": serializers.CharField(),
                        "metrics": serializers.DictField(child=serializers.FloatField()),
                        "choosing": serializers.BooleanField(
                            help_text="Whether the algorithms were compared here. The others measure the version"
                        ),
                    },
                ),
                "steps": inline_serializer(
                    many=True,
                    help_text="The metrics by how far ahead a forecast lies",
                    fields={
                        "step": serializers.IntegerField(),
                        "metrics": serializers.DictField(child=serializers.FloatField()),
                    },
                ),
                "scores": inline_serializer(
                    many=True,
                    help_text="The metrics of the largest series. Empty without the scope for rows",
                    fields={
                        "key": serializers.ListField(child=serializers.CharField(allow_blank=True)),
                        "rows": serializers.IntegerField(),
                        "metrics": serializers.DictField(child=serializers.FloatField()),
                    },
                ),
                "times": serializers.ListField(child=serializers.CharField()),
                "ahead": serializers.IntegerField(help_text="The place in `times` at which the future begins"),
                "lines": inline_serializer(
                    many=True,
                    help_text="Some series with a value for each of the times. Empty without the scope for rows",
                    fields={
                        "key": serializers.ListField(child=serializers.CharField(allow_blank=True)),
                        "actual": serializers.ListField(child=serializers.FloatField(allow_null=True)),
                        "predicted": serializers.ListField(child=serializers.FloatField(allow_null=True)),
                        "low": serializers.ListField(child=serializers.FloatField(allow_null=True)),
                        "high": serializers.ListField(child=serializers.FloatField(allow_null=True)),
                    },
                ),
                "assumed": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="Columns whose coming values nobody knew, so that their last season was repeated",
                ),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        granted = scope_granted(
            user=request.user, scope=Scope.DATASET_PREVIEW, project=project, environment=self.env, token=request.auth
        )
        training = model_training_get(project=found, node=node, granted=granted, **filters_serializer.validated_data)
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
