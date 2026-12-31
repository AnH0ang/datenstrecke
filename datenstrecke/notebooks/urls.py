from django.urls import path

from datenstrecke.notebooks import apis

urlpatterns = [
    path("gates/notebook", apis.GateNotebookApi.as_view(), name="gate-notebook"),
    path("gates/notebook-domain", apis.GateNotebookDomainApi.as_view(), name="gate-notebook-domain"),
    path("projects/<slug:project>/notebooks", apis.NotebookListApi.as_view(), name="notebook-list"),
    path("projects/<slug:project>/notebooks/create", apis.NotebookCreateApi.as_view(), name="notebook-create"),
    path(
        "projects/<slug:project>/notebooks/sessions",
        apis.NotebookSessionStartApi.as_view(),
        name="notebook-session-start",
    ),
    path(
        "projects/<slug:project>/notebooks/sessions/<uuid:session>",
        apis.NotebookSessionGetApi.as_view(),
        name="notebook-session-get",
    ),
    path(
        "projects/<slug:project>/notebooks/sessions/<uuid:session>/open",
        apis.NotebookSessionOpenApi.as_view(),
        name="notebook-session-open",
    ),
    path(
        "projects/<slug:project>/notebooks/sessions/<uuid:session>/stop",
        apis.NotebookSessionStopApi.as_view(),
        name="notebook-session-stop",
    ),
]
