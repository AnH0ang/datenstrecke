from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.projects.selectors import project_get
from datenstrecke.registry.selectors import Version, model_version_get, model_version_list
from datenstrecke.registry.services import model_pointer_move
from datenstrecke.runs.apis import CheckResultSerializer, SnapshotSerializer
from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.selectors import metrics_of


class ModelGetApi(BaseApi):
    """Versions of a model with their metrics, evaluations and the environments that use them."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        class VersionSerializer(serializers.Serializer):
            class EvaluationSerializer(serializers.Serializer):
                node = serializers.CharField()
                fingerprint = serializers.CharField()
                built_at = serializers.DateTimeField()
                metrics = serializers.SerializerMethodField()
                report = serializers.JSONField(source="manifest.report", allow_null=True)

                def get_metrics(self, snapshot: Snapshot) -> dict[str, float]:
                    return metrics_of(snapshot)

            version = serializers.CharField(source="snapshot.manifest.model.version")
            run_id = serializers.CharField(source="snapshot.manifest.model.run_id")
            task = serializers.CharField(source="snapshot.manifest.model.task")
            target = serializers.CharField(source="snapshot.manifest.model.target")
            features = serializers.ListField(child=serializers.CharField(), source="snapshot.manifest.model.features")
            params = serializers.DictField(source="snapshot.manifest.model.params")
            trained_on = serializers.CharField(source="snapshot.manifest.model.trained_on")
            metrics = serializers.SerializerMethodField()
            importance = serializers.SerializerMethodField()
            lock = serializers.SerializerMethodField()
            snapshot = SnapshotSerializer()
            environments = serializers.ListField(child=serializers.CharField())
            checks = CheckResultSerializer(many=True)
            evaluations = EvaluationSerializer(many=True)

            def get_importance(self, version: Version) -> list[list[str | float]]:
                report = version.snapshot.manifest.get("report")
                return report["importance"] if report else []

            def get_lock(self, version: Version) -> str:
                return version.snapshot.manifest["model"].get("lock", "")

            def get_metrics(self, version: Version) -> dict[str, float]:
                return metrics_of(version.snapshot)

        node = serializers.CharField()
        versions = VersionSerializer(many=True)

    def get(self, request: Request, project: str, node: str) -> Response:
        return self.answer({"node": node, "versions": model_version_list(project=project_get(slug=project), node=node)})


class ModelPointerMoveApi(BaseApi):
    """Make a version the current one in an environment, forward or back."""

    scope = Scope.MODEL_PROMOTE

    class InputSerializer(serializers.Serializer):
        fingerprint = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        environment = serializers.CharField()
        fingerprint = serializers.CharField()

    def post(self, request: Request, project: str, node: str) -> Response:
        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, **self.read(request))
        return self.answer(model_pointer_move(project=found, environment=self.env, snapshot=snapshot, actor=self.user))
