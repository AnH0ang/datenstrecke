from django.urls import path

from datenstrecke.reports.apis.drafts import ReportDraftApi
from datenstrecke.reports.apis.reports import ReportGetApi, ReportListApi

urlpatterns = [
    path("projects/<slug:project>/reports", ReportListApi.as_view(), name="report-list"),
    path("projects/<slug:project>/reports/<slug:report>", ReportGetApi.as_view(), name="report-get"),
    # Beside the reports, because one of them can be called draft.
    path("projects/<slug:project>/report-draft", ReportDraftApi.as_view(), name="report-draft"),
]
