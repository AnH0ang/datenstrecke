import json
from typing import Any

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import Api
from datenstrecke.engine.schemas import check_schema, connection_schema, flow_schema, manifest_schema
from datenstrecke.flows.selectors import code_get, graph_get, step_list
from datenstrecke.flows.services import overrides_check, preview_start, task_run
from datenstrecke.projects.apis import REF, ref_of
from datenstrecke.projects.selectors import environment_commit, project_get
from datenstrecke.runs.selectors import durations_usual

ARROW = "application/vnd.apache.arrow.stream"


class DiagnosticSerializer(serializers.Serializer):
    severity = serializers.ChoiceField(choices=["error", "warning"])
    message = serializers.CharField()
    file = serializers.CharField(allow_blank=True)
    node = serializers.CharField(allow_null=True)
    field = serializers.CharField(allow_blank=True)
    line = serializers.IntegerField()
    code = serializers.CharField()


class Overrides(serializers.Serializer):
    """Unsaved text of flows and of the manifest, by path."""

    overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)


class GraphGetApi(Api):
    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        class GraphNodeSerializer(serializers.Serializer):
            node = serializers.CharField()
            flow = serializers.CharField()
            type = serializers.CharField(allow_blank=True)
            kind = serializers.CharField()
            description = serializers.CharField(allow_blank=True)
            group = serializers.CharField(allow_null=True)
            needs = serializers.ListField(child=serializers.CharField())
            columns = serializers.DictField(child=serializers.CharField())

        nodes = GraphNodeSerializer(many=True)
        diagnostics = DiagnosticSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        return self.answer(graph_get(project=project_get(slug=project), ref=ref_of(request)))


class CheckRunApi(Api):
    """Diagnostics, derived schemas and the state of every node, for the files as they are being edited."""

    scope = Scope.DATASET_READ
    audited = False

    class InputSerializer(Overrides):
        pass

    class OutputSerializer(serializers.Serializer):
        class StepStateSerializer(serializers.Serializer):
            action = serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"])
            reason = serializers.CharField()
            fingerprint = serializers.CharField()
            settled = serializers.BooleanField()

        diagnostics = DiagnosticSerializer(many=True)
        schemas = serializers.DictField(
            child=serializers.DictField(child=serializers.DictField(child=serializers.CharField())),
            help_text="Node, then output, then column to type",
        )
        ops = serializers.DictField(
            child=serializers.ListField(child=serializers.DictField(child=serializers.CharField())),
            help_text="Schemas before the first op and after each op of a query node",
        )
        steps = serializers.DictField(child=StepStateSerializer())

    def post(self, request: Request, project: str) -> Response:
        overrides = overrides_check(self.read(request)["overrides"])
        found = project_get(slug=project)
        return self.answer(task_run(project=found, environment=self.env, task="inspect", overrides=overrides))


class PlanStepSerializer(serializers.Serializer):
    node = serializers.CharField()
    type = serializers.CharField()
    action = serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"])
    reason = serializers.CharField()
    fingerprint = serializers.CharField()
    needs = serializers.ListField(child=serializers.CharField())
    settled = serializers.BooleanField()
    pool = serializers.CharField()
    usual_duration = serializers.FloatField(allow_null=True)


class PlanCreateApi(Api):
    """Plan a build without running it."""

    scope = Scope.RUN_READ
    audited = False
    parameters = [REF]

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
        steps = PlanStepSerializer(many=True)

    def post(self, request: Request, project: str) -> Response:
        values, found = self.read(request), project_get(slug=project)
        day = values.pop("run_date")
        extra = {"run_date": day.isoformat()} if day else {}
        commit = request.query_params.get("ref") or environment_commit(project=found, environment=self.env)
        plan = task_run(project=found, environment=self.env, commit=commit, task="plan", **values, **extra)
        usual = durations_usual(project=found, nodes=[step["node"] for step in plan["steps"]])
        for step in plan["steps"]:
            step["usual_duration"] = usual.get(step["node"])
        return self.answer(plan)


class PreviewCreateApi(Api):
    """Rows of a node as an Arrow stream. The header `X-Preview` holds what is known about them."""

    scope = Scope.DATASET_PREVIEW
    OutputSerializer = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(Overrides):
        node = serializers.CharField()
        output = serializers.CharField(allow_blank=True, default="")
        ops = serializers.IntegerField(allow_null=True, default=None, min_value=0)
        rows = serializers.IntegerField(default=1000, min_value=1, max_value=10_000)
        limit = serializers.IntegerField(default=100_000, min_value=1, max_value=10_000_000)
        violations = serializers.IntegerField(allow_null=True, default=None, min_value=0)
        params = serializers.DictField(default=dict)

    def post(self, request: Request, project: str) -> HttpResponse:
        values = self.read(request)
        self.kwargs["node"] = values["node"]
        answer, data = preview_start(
            project=project_get(slug=project),
            environment=self.env,
            overrides=values.pop("overrides"),
            params=values.pop("params"),
            request=dict(values),
        )
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response


class CodeGetApi(Api):
    """A query or sql node as Polars code."""

    scope = Scope.FLOW_READ
    audited = False
    parameters = [OpenApiParameter("env", str, required=True)]

    class InputSerializer(Overrides):
        node = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        code = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        values = self.read(request)
        code = code_get(
            project=project_get(slug=project),
            environment=self.env,
            node=values["node"],
            overrides=overrides_check(values["overrides"]),
        )
        return self.answer({"code": code})


class StepListApi(Api):
    """The Python functions that a node can run, read from their source text."""

    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        class StepFunctionSerializer(serializers.Serializer):
            class StepParamSerializer(serializers.Serializer):
                name = serializers.CharField()
                type = serializers.CharField()
                required = serializers.BooleanField()
                default = serializers.JSONField(allow_null=True)

            function = serializers.CharField()
            file = serializers.CharField()
            line = serializers.IntegerField()
            description = serializers.CharField(allow_blank=True)
            inputs = serializers.DictField(child=serializers.CharField())
            params = StepParamSerializer(many=True)
            returns = serializers.CharField(allow_null=True)

        steps = StepFunctionSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        return self.answer({"steps": step_list(project=project_get(slug=project), ref=ref_of(request))})


class TestRunApi(Api):
    """Run the flow tests of a branch against their fixtures."""

    __test__ = False
    scope = Scope.FLOW_RUN

    class OutputSerializer(serializers.Serializer):
        class TestSerializer(serializers.Serializer):
            __test__ = False
            file = serializers.CharField()
            name = serializers.CharField()
            node = serializers.CharField()
            passed = serializers.BooleanField()
            message = serializers.CharField(allow_blank=True)

        tests = TestSerializer(many=True)

    def post(self, request: Request, project: str) -> Response:
        return self.answer(task_run(project=project_get(slug=project), environment=self.env, task="test"))


class SchemaApi(Api):
    """The JSON Schema of the file format. It is the same for everybody."""

    public = True
    OutputSerializer = OpenApiTypes.OBJECT

    def schema_get(self) -> dict[str, Any]:
        raise NotImplementedError

    def get(self, request: Request) -> Response:
        response = Response(self.schema_get())
        response["Cache-Control"] = "public, max-age=300"
        return response


class FlowSchemaGetApi(SchemaApi):
    def schema_get(self) -> dict[str, Any]:
        return flow_schema()


class ManifestSchemaGetApi(SchemaApi):
    def schema_get(self) -> dict[str, Any]:
        return manifest_schema()


class ConnectionSchemaGetApi(SchemaApi):
    def schema_get(self) -> dict[str, Any]:
        return connection_schema()


class CheckSchemaGetApi(SchemaApi):
    def schema_get(self) -> dict[str, Any]:
        return check_schema()
