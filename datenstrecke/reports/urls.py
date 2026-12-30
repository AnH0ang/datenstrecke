from django.urls import path

from datenstrecke.reports import apis

urlpatterns = [
    path("projects/<slug:project>/reports", apis.ReportListApi.as_view(), name="report-list"),
    path("projects/<slug:project>/reports/<slug:report>", apis.ReportGetApi.as_view(), name="report-get"),
    # Beside the reports, because one of them can be called draft.
    path("projects/<slug:project>/report-draft", apis.ReportDraftApi.as_view(), name="report-draft"),
]
