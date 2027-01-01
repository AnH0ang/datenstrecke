from django.urls import path

from datenstrecke.authentication.apis import (
    accounts,
    invitations,
    passwords,
    second_factors,
    service_accounts,
    session,
    sign_ups,
    tokens,
    usage,
)

urlpatterns = [
    path("session", session.SessionGetApi.as_view(), name="session-get"),
    path("session/create", session.SessionCreateApi.as_view(), name="session-create"),
    path("session/confirm", session.SessionConfirmApi.as_view(), name="session-confirm"),
    path("session/hand-over", session.SessionHandOverApi.as_view(), name="session-hand-over"),
    path("session/redeem", session.SessionRedeemApi.as_view(), name="session-redeem"),
    path("session/delete", session.SessionDeleteApi.as_view(), name="session-delete"),
    path("account/sign-up", sign_ups.SignUpGetApi.as_view(), name="sign-up-get"),
    path("account/sign-up/begin", sign_ups.SignUpBeginApi.as_view(), name="sign-up-begin"),
    path("account/delete", accounts.AccountDeleteApi.as_view(), name="account-delete"),
    path("account/create", sign_ups.AccountCreateApi.as_view(), name="account-create"),
    path("account/password/change", passwords.PasswordChangeApi.as_view(), name="password-change"),
    path("account/password/forget", passwords.PasswordForgetApi.as_view(), name="password-forget"),
    path("account/password/reset", passwords.PasswordResetApi.as_view(), name="password-reset"),
    path("account/second-factor", second_factors.SecondFactorGetApi.as_view(), name="second-factor-get"),
    path("account/second-factor/begin", second_factors.SecondFactorBeginApi.as_view(), name="second-factor-begin"),
    path(
        "account/second-factor/confirm", second_factors.SecondFactorConfirmApi.as_view(), name="second-factor-confirm"
    ),
    path("account/second-factor/remove", second_factors.SecondFactorRemoveApi.as_view(), name="second-factor-remove"),
    path("account/usage/answer", usage.UsageAnswerApi.as_view(), name="usage-answer"),
    path("instance/second-factors", second_factors.SecondFactorListApi.as_view(), name="second-factor-list"),
    path(
        "instance/second-factors/<uuid:account>/remove",
        second_factors.SecondFactorTakeApi.as_view(),
        name="second-factor-take",
    ),
    path("invitation", invitations.InvitationGetApi.as_view(), name="invitation-get"),
    path("invitation/accept", invitations.InvitationAcceptApi.as_view(), name="invitation-accept"),
    path("tokens", tokens.TokenListApi.as_view(), name="token-list"),
    path("tokens/create", tokens.TokenCreateApi.as_view(), name="token-create"),
    path("tokens/<uuid:token>/revoke", tokens.TokenRevokeApi.as_view(), name="token-revoke"),
    path(
        "projects/<slug:project>/service-accounts",
        service_accounts.ServiceAccountListApi.as_view(),
        name="service-account-list",
    ),
    path(
        "projects/<slug:project>/service-accounts/create",
        service_accounts.ServiceAccountCreateApi.as_view(),
        name="service-account-create",
    ),
    path(
        "projects/<slug:project>/service-accounts/<uuid:account>/delete",
        service_accounts.ServiceAccountDeleteApi.as_view(),
        name="service-account-delete",
    ),
    path(
        "projects/<slug:project>/service-accounts/<uuid:account>/tokens",
        service_accounts.ServiceTokenCreateApi.as_view(),
        name="service-token-create",
    ),
    path(
        "projects/<slug:project>/tokens/<uuid:token>/revoke",
        service_accounts.ServiceTokenRevokeApi.as_view(),
        name="service-token-revoke",
    ),
]
