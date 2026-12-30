from django.urls import path

from datenstrecke.catalog import apis

urlpatterns = [
    path("catalog/search", apis.CatalogSearchApi.as_view(), name="catalog-search"),
    path("projects/<slug:project>/shared", apis.SharedListApi.as_view(), name="shared-list"),
    path("projects/<slug:project>/readers", apis.ReaderListApi.as_view(), name="reader-list"),
]
