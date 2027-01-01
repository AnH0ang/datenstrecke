from io import StringIO

import pytest
from allauth.account.models import EmailAddress
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry, RoleBinding
from datenstrecke.access.services.audit import audit_record
from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.services.accounts import account_welcome
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.organizations.models import Organization
from datenstrecke.projects.services.projects import project_create
from datenstrecke.runs.models import Run
from datenstrecke.runs.tests.utils import build
from datenstrecke.users.models import User
from datenstrecke.users.tests.factories import UserFactory

ADDRESS = reverse("api:authentication:account-delete")


@pytest.fixture
def pat(shop):
    user = UserFactory(email="pat@example.com", first_name="Pat", last_name="Smith")
    BindingFactory(user=user, project=shop, role_name="admin")
    return user


def test_nothing_says_who_somebody_was(pat, shop, owner, inline, client_of):
    build(shop, pat, inline)
    EmailAddress.objects.create(user=pat, email=pat.email, verified=True)
    account = shop.service_accounts.get()
    token_create(owner=pat, project=shop, name="mine", scopes=["flow:read"], days=5)
    token_create(owner=account, project=shop, name="ci", scopes=["flow:run"], days=5, actor=pat)
    audit_record(actor=owner, operation="member_create", project="shop", target="pat@example.com as admin")
    audit_record(actor=owner, operation="member_create", project="shop", target="spat@example.com as viewer")
    client = client_of(pat)
    assert client.post(ADDRESS, {"confirm": "somebody@example.com"}, format="json").status_code == 400
    assert client.post(ADDRESS, {"confirm": "Pat@Example.com"}, format="json").json() == {"deleted": True}
    assert client.get(reverse("api:projects:project-list")).status_code == 401

    pat.refresh_from_db()
    assert (pat.email, pat.label, pat.is_active) == ("", "Deleted account", False)
    assert Run.objects.get().created_by == pat
    assert not Token.objects.exists()
    assert not RoleBinding.objects.filter(user=pat).exists()
    entries = AuditEntry.objects.all()
    assert not entries.filter(principal__contains="pat@").exists()
    assert {*entries.filter(operation="member_create").values_list("target", flat=True)} == {
        f"{pat.username} as admin",
        "spat@example.com as viewer",
    }
    # The address is free again.
    assert UserFactory(email="pat@example.com").pk != pat.pk


def test_the_last_administrator_stays(owner, client_of):
    refused = client_of(owner).post(ADDRESS, {"confirm": owner.email}, format="json")
    assert refused.json()["errors"][0]["code"] == "last_admin"
    BindingFactory(user=UserFactory(is_active=False), role_name="instance-admin")
    assert client_of(owner).post(ADDRESS, {"confirm": owner.email}, format="json").status_code == 400
    BindingFactory(user=UserFactory(), role_name="instance-admin")
    assert client_of(owner).post(ADDRESS, {"confirm": owner.email}, format="json").status_code == 200


def test_an_administrator_by_a_pattern_is_one_as_well(owner, client_of):
    BindingFactory(user=UserFactory(), role=RoleFactory(scopes=["instance:*"]))
    assert client_of(owner).post(ADDRESS, {"confirm": owner.email}, format="json").status_code == 200


def test_an_organization_of_one_goes_along_once_it_is_empty(settings, server, owner, client_of):
    settings.SIGN_UP_ORGANIZATIONS = True
    user = UserFactory(email="solo@example.com")
    account_welcome(user=user)
    own = Organization.objects.get(created_by=user)
    project = project_create(slug="mine", actor=user, organization=own)
    refused = client_of(user).post(ADDRESS, {"confirm": user.email}, format="json").json()["errors"][0]
    assert (refused["code"], own.name in refused["detail"]) == ("last_admin", True)
    project.delete()
    assert client_of(user).post(ADDRESS, {"confirm": user.email}, format="json").status_code == 200
    assert not Organization.objects.filter(id=own.id).exists()


def test_a_token_deletes_nobody(pat, shop):
    _, secret = token_create(owner=pat, project=shop, name="ci", scopes=["flow:read"], days=5)
    client = APIClient(headers={"Authorization": f"Bearer {secret}"})
    assert client.post(ADDRESS, {"confirm": pat.email}, format="json").status_code == 403
    assert User.objects.get(id=pat.id).is_active


def test_the_operator_does_it_for_somebody(pat):
    out = StringIO()
    call_command("account_delete", "pat@example.com", stdout=out)
    assert "is deleted" in out.getvalue()
    with pytest.raises(CommandError, match="Nobody has the address"):
        call_command("account_delete", "pat@example.com")
