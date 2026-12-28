from allauth.socialaccount.providers.github import views as github
from allauth.socialaccount.providers.openid_connect import views as oidc
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import RedirectView, TemplateView

studio = never_cache(ensure_csrf_cookie(TemplateView.as_view(template_name="studio.html")))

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
    # The Studio has a router of its own. What is missing below these paths is an error and not the page, so that a tab
    # from before an update notices that its files are gone.
    re_path(r"^(?!(?:api|accounts|admin|static)(?:/|$))", studio),
]
