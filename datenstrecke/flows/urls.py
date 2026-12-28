from django.urls import path

from datenstrecke.flows import apis

urlpatterns = [
    path("schema/flow.json", apis.FlowSchemaGetApi.as_view(), name="flow-schema-get"),
    path("schema/manifest.json", apis.ManifestSchemaGetApi.as_view(), name="manifest-schema-get"),
    path("schema/connection.json", apis.ConnectionSchemaGetApi.as_view(), name="connection-schema-get"),
    path("schema/check.json", apis.CheckSchemaGetApi.as_view(), name="check-schema-get"),
    path("schema/report.json", apis.ReportSchemaGetApi.as_view(), name="report-schema-get"),
    path("projects/<slug:project>/graph", apis.GraphGetApi.as_view(), name="graph-get"),
    path("projects/<slug:project>/check", apis.CheckRunApi.as_view(), name="check-run"),
    path("projects/<slug:project>/plan", apis.PlanCreateApi.as_view(), name="plan-create"),
    path("projects/<slug:project>/preview", apis.PreviewCreateApi.as_view(), name="preview-create"),
    path("projects/<slug:project>/profile", apis.ProfileRunApi.as_view(), name="profile-run"),
    path("projects/<slug:project>/code", apis.CodeGetApi.as_view(), name="code-get"),
    path("projects/<slug:project>/steps", apis.StepListApi.as_view(), name="step-list"),
    path("projects/<slug:project>/tests", apis.TestRunApi.as_view(), name="test-run"),
]
