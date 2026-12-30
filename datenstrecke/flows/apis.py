import json

from django.conf import settings
from django.http import HttpResponse
from django.utils.translation import get_language
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.schemas import Subject
from datenstrecke.flows.selectors import code_get, graph_get, schema_get
from datenstrecke.flows.services import check_run, flow_tests_run, plan_create, preview_start, profile_run
from datenstrecke.projects.models import MAIN, branch_of
from datenstrecke.projects.selectors.files import code_is_new
from datenstrecke.projects.selectors.projects import definition_get, project_get

ARROW = "application/vnd.apache.arrow.stream"


class GraphGetApi(BaseApi):
    """The datasets and transforms of a branch or commit, with the problems that show without looking at data."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        nodes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "role": serializers.ChoiceField(choices=ROLES),
                "flow": serializers.CharField(),
                "type": serializers.CharField(
                    allow_blank=True, help_text="Of the transform, or of what writes the dataset"
                ),
                "kind": serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation"),
                "description": serializers.CharField(allow_blank=True),
                "owner": serializers.CharField(allow_blank=True, help_text="Of a dataset: who answers for it"),
                "tags": serializers.ListField(child=serializers.CharField()),
                "trust": serializers.ChoiceField(choices=["certified", "deprecated"], allow_blank=True),
                "instead": serializers.CharField(allow_blank=True, help_text="What to use for a deprecated dataset"),
                "group": serializers.CharField(allow_null=True),
                "needs": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="What a transform reads, or the transform that writes a dataset",
                ),
                "columns": serializers.DictField(child=serializers.CharField()),
            },
        )
        diagnostics = inline_serializer(
            many=True,
            fields={
                "severity": serializers.ChoiceField(choices=["error", "warning"]),
                "message": serializers.CharField(),
                "file": serializers.CharField(allow_blank=True),
                "node": serializers.CharField(allow_null=True),
                "field": serializers.CharField(allow_blank=True),
                "line": serializers.IntegerField(),
                "code": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        graph = graph_get(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(graph).data
        return Response(data)


class CheckRunApi(BaseApi):
    """Diagnostics, derived schemas and the state of every step, for the files as they are being edited."""

    scope = Scope.DATASET_READ
    audited = False

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        diagnostics = inline_serializer(
            many=True,
            fields={
                "severity": serializers.ChoiceField(choices=["error", "warning"]),
                "message": serializers.CharField(),
                "file": serializers.CharField(allow_blank=True),
                "node": serializers.CharField(allow_null=True),
                "field": serializers.CharField(allow_blank=True),
                "line": serializers.IntegerField(),
                "code": serializers.CharField(),
            },
        )
        schemas = serializers.DictField(
            child=serializers.DictField(child=serializers.CharField()),
            help_text="Dataset, then column to type",
        )
        ops = serializers.DictField(
            child=serializers.ListField(child=serializers.DictField(child=serializers.CharField())),
            help_text="Schemas before the first op and after each op of a query transform",
        )
        steps = serializers.DictField(
            child=inline_serializer(
                fields={
                    "type": serializers.CharField(),
                    "outputs": serializers.ListField(child=serializers.CharField()),
                    "action": serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"]),
                    "reason": serializers.CharField(),
                    "fingerprint": serializers.CharField(),
                    "settled": serializers.BooleanField(),
                }
            ),
            help_text="By transform, or by dataset for one that is read",
        )

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        overrides, found = serializer.validated_data["overrides"], project_get(slug=project)
        # A check asks the connections of the project, so what nobody has saved yet takes the scope for saving it.
        editor = scope_granted(
            user=request.user, scope=Scope.FLOW_WRITE, project=project, environment="", token=request.auth
        )
        if overrides and not editor:
            self.permission_denied(request, message=f"Missing scope {Scope.FLOW_WRITE}")
        # It runs the code of python transforms as well, which has a scope of its own.
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        result = check_run(project=found, environment=self.env, overrides=overrides)
        data = self.OutputSerializer(result).data
        return Response(data)


class PlanCreateApi(BaseApi):
    """Plan a build without running it."""

    scope = Scope.RUN_READ
    audited = False

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(
            default="", allow_blank=True, help_text="Branch or commit. That of env when omitted"
        )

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
        steps = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(help_text="A transform, or a dataset that is read from its connection"),
                "type": serializers.CharField(),
                "outputs": serializers.ListField(child=serializers.CharField(), help_text="The datasets of the step"),
                "action": serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"]),
                "reason": serializers.CharField(),
                "fingerprint": serializers.CharField(),
                "needs": serializers.ListField(child=serializers.CharField()),
                "settled": serializers.BooleanField(),
                "pool": serializers.CharField(),
                "usual_duration": serializers.FloatField(allow_null=True),
                "found_in": serializers.CharField(
                    allow_blank=True, help_text="The environment that has the snapshot which is reused"
                ),
            },
        )

    def post(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        plan = plan_create(
            project=project_get(slug=project),
            environment=self.env,
            **filters_serializer.validated_data,
            **serializer.validated_data,
        )
        data = self.OutputSerializer(plan).data
        return Response(data)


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
        sample = inline_serializer(
            required=False,
            fields={
                "kind": serializers.ChoiceField(choices=["first", "last", "random", "key", "filter"]),
                "by": serializers.CharField(
                    allow_blank=True, default="", help_text="The column of key, or the condition of filter"
                ),
            },
            help_text="Which rows of the inputs to read. The first ones when omitted",
        )
        column = serializers.CharField(
            allow_blank=True,
            default="",
            help_text="Answers with the most frequent values of this column, as `value` and `count`, not with rows",
        )
        violations = serializers.IntegerField(allow_null=True, default=None, min_value=0)
        params = serializers.DictField(default=dict)

    def post(self, request: Request, project: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        self.kwargs["node"], overrides = values["node"], values.pop("overrides")
        # What nobody has saved yet takes the scope for saving it, because it can ask the connections for anything.
        editor = scope_granted(
            user=request.user, scope=Scope.FLOW_WRITE, project=project, environment="", token=request.auth
        )
        if overrides and not editor:
            self.permission_denied(request, message=f"Missing scope {Scope.FLOW_WRITE}")
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        answer, data = preview_start(
            project=found,
            environment=self.env,
            overrides=overrides,
            params=values.pop("params"),
            request=dict(values),
        )
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response


class ProfileRunApi(BaseApi):
    """What the columns of a preview hold, and the steps that fit them. It takes what the preview takes."""

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        node = serializers.CharField(help_text="A dataset or a transform")
        output = serializers.CharField(allow_blank=True, default="", help_text="For a transform: the output port")
        ops = serializers.IntegerField(allow_null=True, default=None, min_value=0)
        limit = serializers.IntegerField(default=100_000, min_value=1, max_value=10_000_000)
        sample = inline_serializer(
            required=False,
            fields={
                "kind": serializers.ChoiceField(choices=["first", "last", "random", "key", "filter"]),
                "by": serializers.CharField(
                    allow_blank=True, default="", help_text="The column of key, or the condition of filter"
                ),
            },
            help_text="Which rows of the inputs to read. The first ones when omitted",
        )
        params = serializers.DictField(default=dict)

    class OutputSerializer(serializers.Serializer):
        rows = serializers.IntegerField(help_text="How many rows were looked at")
        columns = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "type": serializers.CharField(),
                "nulls": serializers.IntegerField(),
                "distinct": serializers.IntegerField(allow_null=True),
                "min": serializers.JSONField(allow_null=True),
                "max": serializers.JSONField(allow_null=True),
                "mean": serializers.FloatField(allow_null=True),
                "histogram": inline_serializer(
                    many=True,
                    fields={
                        "label": serializers.CharField(),
                        "count": serializers.IntegerField(),
                    },
                ),
                "suggestions": inline_serializer(
                    many=True,
                    fields={
                        "title": serializers.CharField(),
                        "reason": serializers.CharField(help_text="What was found in the column"),
                        "op": serializers.DictField(help_text="An entry for the ops of a query transform"),
                    },
                ),
            },
        )

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        self.kwargs["node"], overrides = values["node"], values.pop("overrides")
        # What nobody has saved yet takes the scope for saving it, because it can ask the connections for anything.
        editor = scope_granted(
            user=request.user, scope=Scope.FLOW_WRITE, project=project, environment="", token=request.auth
        )
        if overrides and not editor:
            self.permission_denied(request, message=f"Missing scope {Scope.FLOW_WRITE}")
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        result = profile_run(
            project=found,
            environment=self.env,
            overrides=overrides,
            params=values.pop("params"),
            request=dict(values),
        )
        data = self.OutputSerializer(result).data
        return Response(data)


class CodeGetApi(BaseApi):
    """A query or sql transform as Polars code."""

    scope = Scope.FLOW_READ
    audited = False

    class FilterSerializer(serializers.Serializer):
        env = serializers.CharField(help_text="Environment name")

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        node = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        code = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        environment = filters_serializer.validated_data["env"]
        code = code_get(project=project_get(slug=project), environment=environment, **serializer.validated_data)
        data = self.OutputSerializer({"code": code}).data
        return Response(data)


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


class TestRunApi(BaseApi):
    """Run the flow tests of a branch against their fixtures."""

    __test__ = False
    scope = Scope.FLOW_RUN

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(
            default="", allow_blank=True, help_text="Branch or commit. That of env when omitted"
        )

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows, of the manifest and of files in `tests/`, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        tests = inline_serializer(
            many=True,
            fields={
                "__test__": False,
                "file": serializers.CharField(),
                "name": serializers.CharField(),
                "transform": serializers.CharField(allow_blank=True),
                "passed": serializers.BooleanField(),
                "message": serializers.CharField(allow_blank=True),
            },
        )

    def post(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ref, overrides = filters_serializer.validated_data["ref"], serializer.validated_data["overrides"]
        found = project_get(slug=project)
        # A test runs the code of its transform, so trying code out takes the same scope as saving it.
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[ref or branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        result = flow_tests_run(project=found, environment=self.env, ref=ref, overrides=overrides)
        data = self.OutputSerializer(result).data
        return Response(data)


class BaseSchemaApi(BaseApi):
    """The JSON Schema of a part of the file format, with its descriptions in the language of the reader."""

    public = True
    subject: Subject
    responses = OpenApiTypes.OBJECT

    def get(self, request: Request) -> Response:
        schema = schema_get(subject=self.subject, language=get_language() or settings.LANGUAGE_CODE)
        # The language comes from a cookie or from the browser. The middleware adds the header of the browser itself.
        return Response(schema, headers={"Cache-Control": "public, max-age=300", "Vary": "Cookie"})


class FlowSchemaGetApi(BaseSchemaApi):
    subject = "flow"


class ManifestSchemaGetApi(BaseSchemaApi):
    subject = "manifest"


class ConnectionSchemaGetApi(BaseSchemaApi):
    subject = "connection"


class CheckSchemaGetApi(BaseSchemaApi):
    subject = "check"


class ReportSchemaGetApi(BaseSchemaApi):
    subject = "report"
