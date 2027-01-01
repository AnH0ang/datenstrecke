from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.tests.factories import UserFactory


def test_a_refusal_names_the_scope_and_is_audited(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    response = client_of(user).post(
        reverse("api:runs:run-create", args=["shop"], query={"env": "prod"}), {"targets": []}, format="json"
    )
    assert response.status_code == 403
    assert response.json()["errors"][0]["detail"] == "Missing scope flow:run"
    entry = AuditEntry.objects.latest("id")
    assert (entry.operation, entry.outcome, entry.environment) == ("run_create", "denied", "prod")


def test_nobody_is_signed_in(shop, client):
    response = client.get(reverse("api:projects:project-list"))
    assert response.status_code == 401


def test_effective_scopes_list_the_environments(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="analyst", project=shop, environments="dev")
    found = client_of(user).get(reverse("api:access:scope-list", args=["shop"])).json()
    assert "flow:run" in found["dev"]
    assert "flow:run" not in found["prod"]
    assert "flow:write" in found["prod"]
    assert scopes_effective(user=user, project="other", environment="dev") == []


def test_every_operation_declares_who_may_call_it():
    """An endpoint without a scope must be in this list, on purpose."""
    from django.urls import get_resolver

    from datenstrecke.api.base import BaseApi

    def views(patterns):
        for pattern in patterns:
            if hasattr(pattern, "url_patterns"):
                yield from views(pattern.url_patterns)
            elif isinstance(getattr(pattern.callback, "cls", None), type) and issubclass(pattern.callback.cls, BaseApi):
                yield pattern.callback.cls

    without = {view.__name__ for view in views(get_resolver().url_patterns) if view.scope is None}
    assert without == {
        "AccountCreateApi", "AccountDeleteApi", "SessionGetApi", "SessionCreateApi", "SessionDeleteApi", "TokenListApi",
        "TokenCreateApi",
        "TokenRevokeApi", "OrganizationListApi", "RoleListApi", "ScopeListApi", "ProjectListApi",
        "InboxListApi", "PoolListApi",
        "GateMlflowApi", "GateNotebookApi", "GateNotebookDomainApi", "FlowSchemaGetApi",
        "ManifestSchemaGetApi", "ConnectionSchemaGetApi",
        "CheckSchemaGetApi", "ReportSchemaGetApi", "TriggerWebhookCallApi", "CatalogSearchApi", "RunOwnListApi",
        "InvitationGetApi", "InvitationAcceptApi", "PasswordChangeApi", "PasswordForgetApi", "PasswordResetApi",
        "SessionConfirmApi", "SecondFactorGetApi", "SecondFactorBeginApi", "SecondFactorConfirmApi",
        "SecondFactorRemoveApi", "SignUpBeginApi", "SignUpGetApi", "UsageAnswerApi", "SessionHandOverApi",
        "SessionRedeemApi",
    }  # fmt: skip
