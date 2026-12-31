from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import Role
from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.users.tests.factories import UserFactory


def test_a_member_is_added_listed_and_removed(shop, owner, client_of):
    client, person = client_of(owner), UserFactory(first_name="Pat")
    body = {"kind": "person", "principal": person.email, "role": str(Role.objects.get(name="viewer").id)}
    added = client.post(reverse("api:access:member-create", args=["shop"]), body, format="json").json()
    assert (added["name"], added["role"], added["environments"]) == ("Pat", "viewer", "all")
    listed = client.get(reverse("api:access:member-list", args=["shop"])).json()
    assert added["id"] in [binding["id"] for binding in listed["bindings"]]
    assert client.post(reverse("api:access:member-delete", args=["shop", added["id"]])).json() == {"deleted": True}
    assert client.post(reverse("api:access:member-delete", args=["shop", added["id"]])).status_code == 404


def test_a_role_of_the_instance_is_refused(shop, owner, client_of):
    role = Role.objects.get(name="instance-admin")
    body = {"kind": "person", "principal": UserFactory().email, "role": str(role.id)}
    refused = client_of(owner).post(reverse("api:access:member-create", args=["shop"]), body, format="json")
    assert refused.json()["errors"][0]["code"] == "instance_role"


def test_a_token_adds_members_with_the_roles_that_it_holds(shop, owner):
    scopes = ["member:write", "member:read"]
    _, secret = token_create(owner=owner, project=shop, name="ci", scopes=scopes, days=5)
    client = APIClient(headers={"Authorization": f"Bearer {secret}"})
    body = {"kind": "person", "principal": UserFactory().email, "role": str(Role.objects.get(name="viewer").id)}
    address = reverse("api:access:member-create", args=["shop"])
    assert client.post(address, body, format="json").json()["errors"][0]["code"] == "grant_ceiling"
    small = {**body, "role": str(RoleFactory(scopes=["member:read"]).id)}
    assert client.post(address, small, format="json").status_code == 200


def test_a_lead_adds_members_with_the_roles_the_lead_holds(shop, client_of):
    lead = UserFactory()
    BindingFactory(user=lead, project=shop, role_name="admin", environments="dev")
    body = {"kind": "person", "principal": UserFactory().email, "role": str(Role.objects.get(name="viewer").id)}
    address = reverse("api:access:member-create", args=["shop"])
    assert client_of(lead).post(address, body, format="json").json()["errors"][0]["code"] == "grant_ceiling"
    assert client_of(lead).post(address, {**body, "environments": "dev"}, format="json").status_code == 200


def test_a_lead_adds_somebody_whom_the_list_does_not_show(shop, client_of):
    lead, stranger = UserFactory(), UserFactory(first_name="Pat")
    BindingFactory(user=lead, project=shop, role_name="admin")
    client, address = client_of(lead), reverse("api:access:member-list", args=["shop"])
    assert stranger.email not in client.get(address).content.decode()
    body = {"kind": "person", "principal": stranger.email, "role": str(Role.objects.get(name="viewer").id)}
    assert client.post(reverse("api:access:member-create", args=["shop"]), body, format="json").status_code == 200
    assert stranger.email in [item["email"] for item in client.get(address).json()["principals"]]


def test_a_hidden_group_answers_like_one_that_does_not_exist(shop, client_of):
    lead, group = UserFactory(), Group.objects.create(name="hr")
    BindingFactory(user=lead, project=shop, role_name="admin")
    client, address = client_of(lead), reverse("api:access:member-create", args=["shop"])
    body = {"kind": "group", "role": str(Role.objects.get(name="viewer").id)}
    hidden, missing = (
        client.post(address, {**body, "principal": str(number)}, format="json") for number in (group.id, group.id + 1)
    )
    assert (hidden.status_code, hidden.json()) == (404, missing.json())
