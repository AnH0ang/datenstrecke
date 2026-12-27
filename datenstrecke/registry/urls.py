from django.urls import path

from datenstrecke.registry import apis

urlpatterns = [
    path("projects/<slug:project>/models/<slug:node>", apis.ModelGetApi.as_view(), name="model-get"),
    path(
        "projects/<slug:project>/models/<slug:node>/pointer",
        apis.ModelPointerMoveApi.as_view(),
        name="model-pointer-move",
    ),
]
