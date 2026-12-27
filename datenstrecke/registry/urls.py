from django.urls import path

from datenstrecke.registry import apis

urlpatterns = [
    path("projects/<slug:project>/models/<slug:node>", apis.ModelGetApi.as_view(), name="model-get"),
    path(
        "projects/<slug:project>/models/<slug:node>/training",
        apis.ModelTrainingGetApi.as_view(),
        name="model-training-get",
    ),
    path(
        "projects/<slug:project>/models/<slug:node>/code",
        apis.ModelCodeGetApi.as_view(),
        name="model-code-get",
    ),
    path(
        "projects/<slug:project>/models/<slug:node>/notebook",
        apis.ModelNotebookCreateApi.as_view(),
        name="model-notebook-create",
    ),
    path(
        "projects/<slug:project>/models/<slug:node>/pointer",
        apis.ModelPointerMoveApi.as_view(),
        name="model-pointer-move",
    ),
]
