from django.urls import path

from datenstrecke.flows import apis

urlpatterns = [
    path("schema/flow.json", apis.FlowSchemaGetApi.as_view()),
    path("schema/manifest.json", apis.ManifestSchemaGetApi.as_view()),
    path("schema/connection.json", apis.ConnectionSchemaGetApi.as_view()),
    path("schema/check.json", apis.CheckSchemaGetApi.as_view()),
    path("projects/<slug:project>/graph", apis.GraphGetApi.as_view()),
    path("projects/<slug:project>/check", apis.CheckRunApi.as_view()),
    path("projects/<slug:project>/plan", apis.PlanCreateApi.as_view()),
    path("projects/<slug:project>/preview", apis.PreviewCreateApi.as_view()),
    path("projects/<slug:project>/code", apis.CodeGetApi.as_view()),
    path("projects/<slug:project>/steps", apis.StepListApi.as_view()),
    path("projects/<slug:project>/tests", apis.TestRunApi.as_view()),
]
