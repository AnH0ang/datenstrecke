import json

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.engine.schemas import Subject, schema_of
from datenstrecke.flows.selectors import code_get, graph_get
from datenstrecke.flows.services import overrides_check, preview_start, task_run
from datenstrecke.projects.apis import REF, ref_of
from datenstrecke.projects.selectors import definition_get, environment_commit, project_get
from datenstrecke.runs.selectors import durations_usual

ARROW = "application/vnd.apache.arrow.stream"


class GraphGetApi(BaseApi):
    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        class DiagnosticSerializer(serializers.Serializer):
            severity = serializers.ChoiceField(choices=["error", "warning"])
            message = serializers.CharField()
            file = serializers.CharField(allow_blank=True)
            node = serializers.CharField(allow_null=True)
            field = serializers.CharField(allow_blank=True)
            line = serializers.IntegerField()
            code = serializers.CharField()

        class NodeSerializer(serializers.Serializer):
            node = serializers.CharField()
            role = serializers.ChoiceField(choices=ROLES)
            flow = serializers.CharField()
            type = serializers.CharField(allow_blank=True, help_text="Of the transform, or of what writes the dataset")
            kind = serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation")
            description = serializers.CharField(allow_blank=True)
            group = serializers.CharField(allow_null=True)
            needs = serializers.ListField(
                child=serializers.CharField(),
                help_text="What a transform reads, or the transform that writes a dataset",
            )
            columns = serializers.DictField(child=serializers.CharField())

        nodes = NodeSerializer(many=True)
        diagnostics = DiagnosticSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        return self.answer(graph_get(project=project_get(slug=project), ref=ref_of(request)))


class CheckRunApi(BaseApi):
    """Diagnostics, derived schemas and the state of every step, for the files as they are being edited."""

    scope = Scope.DATASET_READ
    audited = False

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        class DiagnosticSerializer(serializers.Serializer):
            severity = serializers.ChoiceField(choices=["error", "warning"])
            message = serializers.CharField()
            file = serializers.CharField(allow_blank=True)
            node = serializers.CharField(allow_null=True)
            field = serializers.CharField(allow_blank=True)
            line = serializers.IntegerField()
            code = serializers.CharField()

        class StepSerializer(serializers.Serializer):
            type = serializers.CharField()
            outputs = serializers.ListField(child=serializers.CharField())
            action = serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"])
            reason = serializers.CharField()
            fingerprint = serializers.CharField()
            settled = serializers.BooleanField()

        diagnostics = DiagnosticSerializer(many=True)
        schemas = serializers.DictField(
            child=serializers.DictField(child=serializers.CharField()),
            help_text="Dataset, then column to type",
        )
        ops = serializers.DictField(
            child=serializers.ListField(child=serializers.DictField(child=serializers.CharField())),
            help_text="Schemas before the first op and after each op of a query transform",
        )
        steps = serializers.DictField(
            child=StepSerializer(), help_text="By transform, or by dataset for one that is read"
        )

    def post(self, request: Request, project: str) -> Response:
        overrides = overrides_check(self.read(request)["overrides"])
        found = project_get(slug=project)
        return self.answer(task_run(project=found, environment=self.env, task="inspect", overrides=overrides))


class PlanCreateApi(BaseApi):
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
        class StepSerializer(serializers.Serializer):
            node = serializers.CharField(help_text="A transform, or a dataset that is read from its connection")
            type = serializers.CharField()
            outputs = serializers.ListField(child=serializers.CharField(), help_text="The datasets of the step")
            action = serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"])
            reason = serializers.CharField()
            fingerprint = serializers.CharField()
            needs = serializers.ListField(child=serializers.CharField())
            settled = serializers.BooleanField()
            pool = serializers.CharField()
            usual_duration = serializers.FloatField(allow_null=True)

        environment = serializers.CharField()
        run_date = serializers.DateField()
        params = serializers.DictField()
        targets = serializers.ListField(child=serializers.CharField())
        steps = StepSerializer(many=True)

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


class PreviewCreateApi(BaseApi):
    """Rows of a dataset, or of what a transform would write, as an Arrow stream.

    The header `X-Preview` holds what is known about them.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        node = serializers.CharField(help_text="A dataset or a transform")
        output = serializers.CharField(allow_blank=True, default="", help_text="For a transform: the output port")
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


class CodeGetApi(BaseApi):
    """A query or sql transform as Polars code."""

    scope = Scope.FLOW_READ
    audited = False
    parameters = [OpenApiParameter("env", str, required=True)]

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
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


class StepListApi(BaseApi):
    """The Python functions that a transform can run, read from their source text."""

    scope = Scope.FLOW_READ
    parameters = [REF]

    class OutputSerializer(serializers.Serializer):
        class StepSerializer(serializers.Serializer):
            class ParamSerializer(serializers.Serializer):
                name = serializers.CharField()
                type = serializers.CharField()
                required = serializers.BooleanField()
                default = serializers.JSONField(allow_null=True)

            function = serializers.CharField()
            file = serializers.CharField()
            line = serializers.IntegerField()
            description = serializers.CharField(allow_blank=True)
            inputs = serializers.DictField(child=serializers.CharField(), help_text="Argument to what it takes")
            params = ParamSerializer(many=True)
            ports = serializers.DictField(child=serializers.CharField(), help_text="Output port to the kind it gives")

        steps = StepSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        definition = definition_get(project=project_get(slug=project), ref=ref_of(request))
        return self.answer({"steps": definition.functions.values()})


class TestRunApi(BaseApi):
    """Run the flow tests of a branch against their fixtures."""

    __test__ = False
    scope = Scope.FLOW_RUN

    class OutputSerializer(serializers.Serializer):
        class TestSerializer(serializers.Serializer):
            __test__ = False
            file = serializers.CharField()
            name = serializers.CharField()
            transform = serializers.CharField(allow_blank=True)
            passed = serializers.BooleanField()
            message = serializers.CharField(allow_blank=True)

        tests = TestSerializer(many=True)

    def post(self, request: Request, project: str) -> Response:
        return self.answer(task_run(project=project_get(slug=project), environment=self.env, task="test"))


class BaseSchemaApi(BaseApi):
    """The JSON Schema of a part of the file format. It is the same for everybody."""

    public = True
    subject: Subject
    responses = OpenApiTypes.OBJECT

    def get(self, request: Request) -> Response:
        return Response(schema_of(self.subject), headers={"Cache-Control": "public, max-age=300"})


class FlowSchemaGetApi(BaseSchemaApi):
    subject = "flow"


class ManifestSchemaGetApi(BaseSchemaApi):
    subject = "manifest"


class ConnectionSchemaGetApi(BaseSchemaApi):
    subject = "connection"


class CheckSchemaGetApi(BaseSchemaApi):
    subject = "check"
