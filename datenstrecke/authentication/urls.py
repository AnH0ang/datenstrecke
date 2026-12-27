from django.urls import path

from datenstrecke.authentication import apis

urlpatterns = [
    path("session", apis.SessionGetApi.as_view(), name="session-get"),
    path("session/create", apis.SessionCreateApi.as_view(), name="session-create"),
    path("session/delete", apis.SessionDeleteApi.as_view(), name="session-delete"),
    path("account/create", apis.AccountCreateApi.as_view(), name="account-create"),
    path("tokens", apis.TokenListApi.as_view(), name="token-list"),
    path("tokens/create", apis.TokenCreateApi.as_view(), name="token-create"),
    path("tokens/<uuid:token>/revoke", apis.TokenRevokeApi.as_view(), name="token-revoke"),
    path("projects/<slug:project>/service-accounts", apis.ServiceAccountListApi.as_view(), name="service-account-list"),
    path(
        "projects/<slug:project>/service-accounts/create",
        apis.ServiceAccountCreateApi.as_view(),
        name="service-account-create",
    ),
    path(
        "projects/<slug:project>/service-accounts/<uuid:account>/delete",
        apis.ServiceAccountDeleteApi.as_view(),
        name="service-account-delete",
    ),
    path(
        "projects/<slug:project>/service-accounts/<uuid:account>/tokens",
        apis.ServiceTokenCreateApi.as_view(),
        name="service-token-create",
    ),
    path(
        "projects/<slug:project>/tokens/<uuid:token>/revoke",
        apis.ServiceTokenRevokeApi.as_view(),
        name="service-token-revoke",
    ),
]
