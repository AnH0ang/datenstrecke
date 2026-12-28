from django.urls import path

from datenstrecke.catalog import apis

urlpatterns = [path("catalog/search", apis.CatalogSearchApi.as_view(), name="catalog-search")]
