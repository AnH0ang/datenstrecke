from django.urls import path

from datenstrecke.reports import apis

urlpatterns = [
    path("projects/<slug:project>/reports", apis.ReportListApi.as_view(), name="report-list"),
    path("projects/<slug:project>/reports/<slug:report>", apis.ReportGetApi.as_view(), name="report-get"),
]
