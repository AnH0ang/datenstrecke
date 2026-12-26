from allauth.socialaccount.providers.openid_connect import views as oidc
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("api/v1/", include("datenstrecke.api.urls")),
    # Only the way to the provider and back. The other pages of allauth let people sign in by a mailed code,
    # or take an e-mail address that nobody has checked.
    path("accounts/oidc/<str:provider_id>/login/", oidc.login, name="openid_connect_login"),
    path("accounts/oidc/<str:provider_id>/login/callback/", oidc.callback, name="openid_connect_callback"),
    path("admin/", admin.site.urls),
]
