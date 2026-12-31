from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

APPS = (
    "authentication",
    "access",
    "organizations",
    "projects",
    "connections",
    "flows",
    "explorations",
    "reports",
    "runs",
    "registry",
    "notebooks",
    "packages",
    "assistant",
    "catalog",
)

urlpatterns = [
    path("schema/openapi.yaml", SpectacularAPIView.as_view(), name="openapi"),
    *(path("", include((f"datenstrecke.{app}.urls", app))) for app in APPS),
]
