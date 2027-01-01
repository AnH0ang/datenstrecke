from django.urls import path

from datenstrecke.explorations.apis.charts import ChartCreateApi
from datenstrecke.explorations.apis.comparisons import ComparisonCreateApi, DataChangeListApi, DifferenceListApi
from datenstrecke.explorations.apis.profiles import ProfileGetApi
from datenstrecke.explorations.apis.queries import QueryExportApi, QueryRunApi
from datenstrecke.explorations.apis.relations import RelationListApi
from datenstrecke.explorations.apis.requests import RequestTryApi
from datenstrecke.explorations.apis.rows import RowListApi

NODE = "projects/<slug:project>/nodes/<slug:node>"

urlpatterns = [
    path(f"{NODE}/rows", RowListApi.as_view(), name="row-list"),
    path(f"{NODE}/profile", ProfileGetApi.as_view(), name="profile-get"),
    path(f"{NODE}/relations", RelationListApi.as_view(), name="relation-list"),
    path(f"{NODE}/comparison", ComparisonCreateApi.as_view(), name="comparison-create"),
    path(f"{NODE}/differences", DifferenceListApi.as_view(), name="difference-list"),
    path("projects/<slug:project>/changes/data", DataChangeListApi.as_view(), name="data-change-list"),
    path("projects/<slug:project>/charts", ChartCreateApi.as_view(), name="chart-create"),
    path("projects/<slug:project>/connections/<slug:name>/request", RequestTryApi.as_view(), name="request-try"),
    path("projects/<slug:project>/query", QueryRunApi.as_view(), name="query-run"),
    path("projects/<slug:project>/query/export", QueryExportApi.as_view(), name="query-export"),
]
