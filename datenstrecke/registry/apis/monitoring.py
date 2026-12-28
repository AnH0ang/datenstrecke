from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.monitoring import model_drift_list, model_quality_list, table_get
from datenstrecke.registry.services.questions import drift_measure

MEASURES = ["psi", "jensen_shannon", "kolmogorov_smirnov", "total_variation"]
STATES = ["passed", "warned", "failed"]


class ModelDriftListApi(BaseApi):
    """The datasets that a model scores, with how far each build was from the training data. The newest comes last."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        datasets = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "checked": serializers.BooleanField(help_text="It has a drift check against the model"),
                "builds": inline_serializer(
                    many=True,
                    fields={
                        "fingerprint": serializers.CharField(source="record.fingerprint"),
                        "built_at": serializers.DateTimeField(source="record.built_at"),
                        "status": serializers.ChoiceField(source="record.status", choices=STATES),
                        "rows": serializers.IntegerField(),
                        "version": serializers.CharField(
                            allow_blank=True, help_text="Of the model. Empty for rows that it did not score"
                        ),
                        "kept": serializers.BooleanField(help_text="The rows are still there"),
                        "columns": inline_serializer(
                            many=True,
                            help_text="What the drift check measured",
                            fields={
                                "name": serializers.CharField(),
                                "measure": serializers.ChoiceField(choices=MEASURES),
                                "value": serializers.FloatField(),
                                "max": serializers.FloatField(),
                                "warn": serializers.FloatField(allow_null=True),
                                "status": serializers.ChoiceField(choices=STATES),
                            },
                        ),
                        "averages": serializers.DictField(
                            child=serializers.FloatField(), help_text="Of each column that a prediction added"
                        ),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        datasets = model_drift_list(project=project_get(slug=project), environment=self.env, node=node)
        data = self.OutputSerializer({"datasets": datasets}).data
        return Response(data)


class ModelDriftGetApi(BaseApi):
    """One build of a dataset beside the training data of a model, column by column, with what the model predicts."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        version = serializers.CharField(help_text="Of the model")
        trained_on = serializers.CharField()
        rows = inline_serializer(fields={"before": serializers.IntegerField(), "after": serializers.IntegerField()})
        checked = serializers.BooleanField(help_text="False when the bounds are the usual ones and nobody chose them")
        columns = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "kind": serializers.ChoiceField(
                    choices=["number", "time", "category", "text"], help_text="Of a free text, the length is compared"
                ),
                "feature": serializers.BooleanField(help_text="The model learns from it"),
                "judged": serializers.BooleanField(help_text="The check looks at it"),
                "importance": serializers.FloatField(
                    allow_null=True, help_text="The share of a feature in what the model depends on"
                ),
                "measure": serializers.ChoiceField(choices=MEASURES),
                "value": serializers.FloatField(),
                "max": serializers.FloatField(),
                "warn": serializers.FloatField(allow_null=True),
                "status": serializers.ChoiceField(choices=STATES),
                "bars": inline_serializer(
                    many=True,
                    help_text="The share of the rows in each part of the values",
                    fields={
                        "label": serializers.CharField(),
                        "title": serializers.CharField(),
                        "before": serializers.FloatField(),
                        "after": serializers.FloatField(),
                    },
                ),
            },
        )
        predictions = inline_serializer(
            fields={
                "source": serializers.CharField(help_text="The dataset whose predictions are the measure"),
                "learned": serializers.BooleanField(help_text="The model learned from these rows"),
                "rows": serializers.IntegerField(),
                "columns": inline_serializer(
                    many=True,
                    fields={
                        "name": serializers.CharField(),
                        "kind": serializers.ChoiceField(choices=["number", "time", "category", "text"]),
                        "measure": serializers.ChoiceField(choices=MEASURES),
                        "value": serializers.FloatField(),
                        "max": serializers.FloatField(),
                        "warn": serializers.FloatField(allow_null=True),
                        "status": serializers.ChoiceField(choices=STATES),
                        "bars": inline_serializer(
                            many=True,
                            fields={
                                "label": serializers.CharField(),
                                "title": serializers.CharField(),
                                "before": serializers.FloatField(),
                                "after": serializers.FloatField(),
                            },
                        ),
                    },
                ),
            }
        )

    def get(self, request: Request, project: str, node: str, dataset: str, fingerprint: str) -> Response:
        found = project_get(slug=project)
        snapshot = table_get(project=found, node=dataset, fingerprint=fingerprint)
        drift = drift_measure(project=found, environment=self.env, node=node, snapshot=snapshot)
        data = self.OutputSerializer(drift).data
        return Response(data)


class ModelQualityListApi(BaseApi):
    """The evaluations of a model, with the metrics and the bounds of each build. The newest comes last."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        evaluations = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "recorded": serializers.BooleanField(
                    help_text="It measures what was said before the truth was known, not what the model says now"
                ),
                "builds": inline_serializer(
                    many=True,
                    fields={
                        "fingerprint": serializers.CharField(source="record.fingerprint"),
                        "built_at": serializers.DateTimeField(source="record.built_at"),
                        "status": serializers.ChoiceField(source="record.status", choices=STATES),
                        "rows": serializers.IntegerField(help_text="How many measured the model"),
                        "version": serializers.CharField(allow_blank=True, help_text="Of the model"),
                        "kept": serializers.BooleanField(help_text="Its report is still there"),
                        "metrics": serializers.DictField(source="record.metrics", child=serializers.FloatField()),
                        "minimized": serializers.ListField(
                            source="record.minimized",
                            child=serializers.CharField(),
                            help_text="The metrics of which less is better",
                        ),
                        "bounds": inline_serializer(
                            many=True,
                            help_text="What the metric checks compared with",
                            fields={
                                "metric": serializers.CharField(),
                                "status": serializers.ChoiceField(choices=["passed", "failed", "waiting"]),
                                "severity": serializers.ChoiceField(choices=["error", "warn"]),
                                "detail": serializers.CharField(allow_blank=True),
                                "min": serializers.FloatField(source="bounds.min", allow_null=True),
                                "max": serializers.FloatField(source="bounds.max", allow_null=True),
                                "warn_min": serializers.FloatField(source="bounds.warn_min", allow_null=True),
                                "warn_max": serializers.FloatField(source="bounds.warn_max", allow_null=True),
                            },
                        ),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        evaluations = model_quality_list(project=project_get(slug=project), environment=self.env, node=node)
        data = self.OutputSerializer({"evaluations": evaluations}).data
        return Response(data)
