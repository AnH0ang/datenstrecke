from django.urls import path

from datenstrecke.explorations import apis

urlpatterns = [
    path("projects/<slug:project>/nodes/<slug:node>/rows", apis.RowListApi.as_view(), name="row-list"),
    path("projects/<slug:project>/nodes/<slug:node>/profile", apis.ProfileGetApi.as_view(), name="profile-get"),
    path("projects/<slug:project>/nodes/<slug:node>/relations", apis.RelationListApi.as_view(), name="relation-list"),
    path("projects/<slug:project>/charts", apis.ChartCreateApi.as_view(), name="chart-create"),
    path("projects/<slug:project>/connections/<slug:name>/request", apis.RequestTryApi.as_view(), name="request-try"),
    path("projects/<slug:project>/query", apis.QueryRunApi.as_view(), name="query-run"),
]
