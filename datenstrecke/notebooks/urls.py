from django.urls import path

from datenstrecke.notebooks import apis

urlpatterns = [
    path("gates/notebook", apis.GateNotebookApi.as_view()),
    path("projects/<slug:project>/notebooks", apis.NotebookListApi.as_view()),
    path("projects/<slug:project>/notebooks/create", apis.NotebookCreateApi.as_view()),
    path("projects/<slug:project>/notebooks/sessions", apis.NotebookSessionStartApi.as_view()),
    path("projects/<slug:project>/notebooks/sessions/<uuid:session>", apis.NotebookSessionGetApi.as_view()),
    path("projects/<slug:project>/notebooks/sessions/<uuid:session>/stop", apis.NotebookSessionStopApi.as_view()),
]
