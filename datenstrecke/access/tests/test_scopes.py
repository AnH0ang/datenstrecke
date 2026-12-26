import pytest

from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.scopes import PRESET_ROLES, Scope
from datenstrecke.access.selectors import scope_granted, scopes_effective
from datenstrecke.access.services import binding_delete, binding_set, role_set
from datenstrecke.authentication.selectors import token_get
from datenstrecke.authentication.services import token_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.runs.tests.factories import BindingFactory, UserFactory


def granted(user, scope, environment="", project="shop", token=None):
    return scope_granted(user=user, scope=scope, project=project, environment=environment, token=token)


def test_everything_is_denied_by_default(shop):
    assert not granted(UserFactory(), Scope.PROJECT_READ)


def test_a_binding_counts_only_in_its_environments(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="developer", project=shop, environments="dev")
    assert granted(user, Scope.FLOW_RUN, "work")
    assert not granted(user, Scope.FLOW_RUN, "prod")
    # These do not depend on the environment.
    assert granted(user, Scope.FLOW_WRITE)
    assert granted(user, Scope.FLOW_READ, "prod")


def test_a_binding_counts_only_in_its_project(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    assert not granted(user, Scope.PROJECT_READ, project="other")
    assert not granted(user, Scope.PROJECT_CREATE, project="")


def test_groups_bring_their_bindings(shop, django_user_model):
    from django.contrib.auth.models import Group

    user, group = UserFactory(), Group.objects.create(name="ml")
    BindingFactory(user=None, group=group, role_name="operator", project=shop, environments="prod")
    assert not granted(user, Scope.RUN_APPROVE, "prod")
    user.groups.add(group)
    assert granted(user, Scope.RUN_APPROVE, "prod")


def test_a_caller_grants_only_what_the_caller_holds(shop):
    lead = UserFactory()
    role = role_set(
        actor=RoleBinding.objects.first().user, name="lead", description="", scopes=["member:write", "flow:read"]
    )
    BindingFactory(user=lead, role=role, project=shop)
    viewer, admin = Role.objects.get(name="viewer"), Role.objects.get(name="admin")
    with pytest.raises(ApplicationError, match="so you cannot grant it"):
        binding_set(role=admin, project=shop, environments="all", actor=lead, user=lead)
    with pytest.raises(ApplicationError):
        binding_set(role=viewer, project=shop, environments="all", actor=lead, user=lead)


def test_preset_roles_cannot_be_edited(shop, owner):
    with pytest.raises(ApplicationError, match="Preset"):
        role_set(actor=owner, role=Role.objects.get(name="viewer"), name="viewer", description="", scopes=["*"])


def test_the_last_administrator_stays(owner):
    with pytest.raises(ApplicationError, match="last instance administrator"):
        binding_delete(binding=RoleBinding.objects.get(user=owner, project=None))


def test_a_token_narrows_its_owner(shop, owner):
    token, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read", "flow:*"], days=5)
    assert secret.startswith("dst_")
    assert secret not in token.digest
    assert token_get(secret=secret) == token
    assert granted(owner, Scope.FLOW_RUN, "prod", token=token)
    assert not granted(owner, Scope.MODEL_PROMOTE, "prod", token=token)
    assert not granted(owner, Scope.FLOW_READ, project="other", token=token)


def test_a_token_cannot_hold_more_than_its_owner(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    with pytest.raises(ApplicationError, match="does not hold flow:write"):
        token_create(owner=user, project=shop, name="x", scopes=["flow:write"], days=5)


def test_an_expired_token_is_nobody(shop, owner):
    from datetime import timedelta

    from django.utils import timezone

    token, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read"], days=5)
    token.expires_at = timezone.now() - timedelta(seconds=1)
    token.save()
    assert token_get(secret=secret) is None


def test_the_preset_admin_holds_every_project_scope():
    assert "project:create" not in PRESET_ROLES["admin"][1]
    assert len(PRESET_ROLES["admin"][1]) == 25


def test_a_refusal_names_the_scope_and_is_audited(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    response = client_of(user).post("/api/v1/projects/shop/build?env=prod", {"targets": []}, format="json")
    assert response.status_code == 403
    assert response.json()["errors"][0]["detail"] == "Missing scope flow:run"
    entry = AuditEntry.objects.latest("id")
    assert (entry.operation, entry.outcome, entry.environment) == ("run_create", "denied", "prod")


def test_nobody_is_signed_in(shop, client):
    response = client.get("/api/v1/projects")
    assert response.status_code == 401


def test_effective_scopes_list_the_environments(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="analyst", project=shop, environments="dev")
    found = client_of(user).get("/api/v1/projects/shop/scopes").json()
    assert "flow:run" in found["dev"]
    assert "flow:run" not in found["prod"]
    assert "flow:write" in found["prod"]
    assert scopes_effective(user=user, project="other", environment="dev") == []


def test_every_operation_declares_who_may_call_it():
    """An endpoint without a scope must be in this list, on purpose."""
    from django.urls import get_resolver

    from datenstrecke.api.base import Api

    def views(patterns):
        for pattern in patterns:
            if hasattr(pattern, "url_patterns"):
                yield from views(pattern.url_patterns)
            elif isinstance(getattr(pattern.callback, "cls", None), type) and issubclass(pattern.callback.cls, Api):
                yield pattern.callback.cls

    without = {view.__name__ for view in views(get_resolver().url_patterns) if view.scope is None}
    assert without == {
        "SessionGetApi", "SessionCreateApi", "SessionDeleteApi", "AccountCreateApi", "TokenListApi", "TokenCreateApi",
        "TokenRevokeApi", "RoleListApi", "ScopeListApi", "ProjectListApi", "InboxListApi", "PoolListApi",
        "GateMlflowApi", "GateNotebookApi", "FlowSchemaGetApi", "ManifestSchemaGetApi", "ConnectionSchemaGetApi",
        "CheckSchemaGetApi",
    }  # fmt: skip
