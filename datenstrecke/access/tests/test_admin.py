import pytest
from django.urls import reverse

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.users.models import User


@pytest.fixture
def back_office(owner, client):
    client.force_login(User.objects.create_superuser("root", "root@example.com", "x"))
    return client


@pytest.mark.parametrize("model", ["role", "rolebinding", "auditentry"])
def test_what_has_rules_is_read_only(back_office, model):
    assert back_office.get(reverse(f"admin:access_{model}_changelist")).status_code == 200
    assert back_office.get(reverse(f"admin:access_{model}_add")).status_code == 403


def test_the_last_administrator_stays_here_too(back_office, owner):
    binding = RoleBinding.objects.get(user=owner, project=None)
    assert back_office.get(reverse("admin:access_rolebinding_change", args=[binding.id])).status_code == 200
    gone = back_office.post(reverse("admin:access_rolebinding_delete", args=[binding.id]), {"post": "yes"})
    assert gone.status_code == 403
    gone = back_office.post(reverse("admin:users_user_delete", args=[owner.id]), {"post": "yes"})
    assert gone.status_code == 403
    assert RoleBinding.objects.filter(id=binding.id).exists()


def test_a_preset_role_keeps_its_scopes(back_office):
    role = Role.objects.get(name="viewer")
    form = {"name": "viewer", "description": "", "scopes": '["*"]', "preset": "on"}
    assert back_office.post(reverse("admin:access_role_change", args=[role.id]), form).status_code == 403
    role.refresh_from_db()
    assert "*" not in role.scopes


def test_no_role_opens_the_back_office(owner, client):
    client.force_login(owner)
    assert client.get(reverse("admin:index")).status_code == 302


def test_accounts_are_not_made_here(back_office):
    assert back_office.get(reverse("admin:users_user_changelist")).status_code == 200
    assert back_office.get(reverse("admin:users_user_add")).status_code == 403
