from django.urls import path

from datenstrecke.authentication import apis

urlpatterns = [
    path("session", apis.SessionGetApi.as_view()),
    path("session/create", apis.SessionCreateApi.as_view()),
    path("session/delete", apis.SessionDeleteApi.as_view()),
    path("account/create", apis.AccountCreateApi.as_view()),
    path("tokens", apis.TokenListApi.as_view()),
    path("tokens/create", apis.TokenCreateApi.as_view()),
    path("tokens/<uuid:token>/revoke", apis.TokenRevokeApi.as_view()),
    path("projects/<slug:project>/service-accounts", apis.ServiceAccountListApi.as_view()),
    path("projects/<slug:project>/service-accounts/create", apis.ServiceAccountCreateApi.as_view()),
    path("projects/<slug:project>/service-accounts/<uuid:account>/delete", apis.ServiceAccountDeleteApi.as_view()),
    path("projects/<slug:project>/service-accounts/<uuid:account>/tokens", apis.ServiceTokenCreateApi.as_view()),
    path("projects/<slug:project>/tokens/<uuid:token>/revoke", apis.ServiceTokenRevokeApi.as_view()),
]
