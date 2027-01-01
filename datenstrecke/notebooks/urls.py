from django.urls import path

from datenstrecke.notebooks.apis.gates import GateNotebookApi, GateNotebookDomainApi
from datenstrecke.notebooks.apis.notebooks import NotebookCreateApi, NotebookListApi
from datenstrecke.notebooks.apis.sessions import (
    NotebookSessionGetApi,
    NotebookSessionOpenApi,
    NotebookSessionStartApi,
    NotebookSessionStopApi,
)

urlpatterns = [
    path("gates/notebook", GateNotebookApi.as_view(), name="gate-notebook"),
    path("gates/notebook-domain", GateNotebookDomainApi.as_view(), name="gate-notebook-domain"),
    path("projects/<slug:project>/notebooks", NotebookListApi.as_view(), name="notebook-list"),
    path("projects/<slug:project>/notebooks/create", NotebookCreateApi.as_view(), name="notebook-create"),
    path(
        "projects/<slug:project>/notebooks/sessions",
        NotebookSessionStartApi.as_view(),
        name="notebook-session-start",
    ),
    path(
        "projects/<slug:project>/notebooks/sessions/<uuid:session>",
        NotebookSessionGetApi.as_view(),
        name="notebook-session-get",
    ),
    path(
        "projects/<slug:project>/notebooks/sessions/<uuid:session>/open",
        NotebookSessionOpenApi.as_view(),
        name="notebook-session-open",
    ),
    path(
        "projects/<slug:project>/notebooks/sessions/<uuid:session>/stop",
        NotebookSessionStopApi.as_view(),
        name="notebook-session-stop",
    ),
]
