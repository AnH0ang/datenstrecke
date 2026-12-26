from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("api/v1/", include("datenstrecke.api.urls")),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
]
