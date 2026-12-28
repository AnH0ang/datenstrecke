from allauth.socialaccount.providers.github import views as github
from allauth.socialaccount.providers.openid_connect import views as oidc
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("api/v1/", include(("datenstrecke.api.urls", "api"))),
    # Only the way to the provider and back. Other pages of allauth let people take an address that nobody checked.
    path("accounts/oidc/<str:provider_id>/login/", oidc.login, name="openid_connect_login"),
    path("accounts/oidc/<str:provider_id>/login/callback/", oidc.callback, name="openid_connect_callback"),
    path("accounts/github/login/", github.oauth2_login, name="github_login"),
    path("accounts/github/login/callback/", github.oauth2_callback, name="github_callback"),
    # Where allauth sends somebody whom it does not let in.
    *(
        path("accounts/refused/", RedirectView.as_view(url="/sign-in?refused=true"), name=name)
        for name in ("socialaccount_signup", "socialaccount_login_cancelled", "account_inactive")
    ),
    path("admin/", admin.site.urls),
    # Last, because it takes every other address.
    path("", include(("datenstrecke.frontend.urls", "frontend"))),
]
