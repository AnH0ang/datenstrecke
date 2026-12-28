from django.urls import path

from datenstrecke.packages import apis

urlpatterns = [
    path("projects/<slug:project>/packages", apis.PackageListApi.as_view(), name="package-list"),
    path("projects/<slug:project>/packages/set", apis.PackageSetApi.as_view(), name="package-set"),
    path("projects/<slug:project>/packages/remove", apis.PackageRemoveApi.as_view(), name="package-remove"),
    path(
        "projects/<slug:project>/packages/changes/<uuid:change>",
        apis.PackageChangeGetApi.as_view(),
        name="package-change-get",
    ),
]
