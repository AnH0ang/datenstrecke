from django.urls import path

from datenstrecke.flows.apis.checks import CheckRunApi
from datenstrecke.flows.apis.code import CodeGetApi
from datenstrecke.flows.apis.flow_tests import TestRunApi
from datenstrecke.flows.apis.graphs import GraphGetApi
from datenstrecke.flows.apis.plans import PlanCreateApi
from datenstrecke.flows.apis.previews import PreviewCreateApi
from datenstrecke.flows.apis.profiles import ProfileRunApi
from datenstrecke.flows.apis.schemas import (
    CheckSchemaGetApi,
    ConnectionSchemaGetApi,
    FlowSchemaGetApi,
    ManifestSchemaGetApi,
    ReportSchemaGetApi,
)
from datenstrecke.flows.apis.steps import StepListApi

urlpatterns = [
    path("schema/flow.json", FlowSchemaGetApi.as_view(), name="flow-schema-get"),
    path("schema/manifest.json", ManifestSchemaGetApi.as_view(), name="manifest-schema-get"),
    path("schema/connection.json", ConnectionSchemaGetApi.as_view(), name="connection-schema-get"),
    path("schema/check.json", CheckSchemaGetApi.as_view(), name="check-schema-get"),
    path("schema/report.json", ReportSchemaGetApi.as_view(), name="report-schema-get"),
    path("projects/<slug:project>/graph", GraphGetApi.as_view(), name="graph-get"),
    path("projects/<slug:project>/check", CheckRunApi.as_view(), name="check-run"),
    path("projects/<slug:project>/plan", PlanCreateApi.as_view(), name="plan-create"),
    path("projects/<slug:project>/preview", PreviewCreateApi.as_view(), name="preview-create"),
    path("projects/<slug:project>/profile", ProfileRunApi.as_view(), name="profile-run"),
    path("projects/<slug:project>/code", CodeGetApi.as_view(), name="code-get"),
    path("projects/<slug:project>/steps", StepListApi.as_view(), name="step-list"),
    path("projects/<slug:project>/tests", TestRunApi.as_view(), name="test-run"),
]
