from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.models import User


def test_an_account_gets_a_token_and_loses_it(shop, owner, client_of):
    client = client_of(owner)
    account = client.post(
        reverse("api:authentication:service-account-create", args=["shop"]), {"name": "ci"}, format="json"
    ).json()
    BindingFactory(user=User.objects.get(id=account["id"]), project=shop)
    address = reverse("api:authentication:service-token-create", args=["shop", account["id"]])
    made = client.post(address, {"name": "github", "scopes": ["project:read"]}, format="json").json()

    ci = APIClient(headers={"Authorization": f"Bearer {made['secret']}"})
    assert ci.get(reverse("api:projects:project-get", args=["shop"])).status_code == 200
    listed = client.get(reverse("api:authentication:service-account-list", args=["shop"])).json()
    assert [token["name"] for token in listed["tokens"]] == ["github"]
    assert {item["name"]: item["built_in"] for item in listed["accounts"]} == {"ci": False, "trigger": True}

    revoke = reverse("api:authentication:service-token-revoke", args=["shop", made["token"]["id"]])
    assert client.post(revoke).json() == {"revoked": True}
    assert ci.get(reverse("api:projects:project-get", args=["shop"])).status_code == 401


def test_the_account_of_the_triggers_stays(shop, owner, client_of):
    account = User.objects.get(username="shop+trigger")
    address = reverse("api:authentication:service-account-delete", args=["shop", account.id])
    assert client_of(owner).post(address).json()["errors"][0]["code"] == "built_in_account"


def test_a_token_makes_no_tokens(shop, owner, client_of):
    body = {"name": "x", "scopes": ["project:read"], "project": "shop"}
    address = reverse("api:authentication:token-create")
    secret = client_of(owner).post(address, body, format="json").json()["secret"]
    refused = APIClient(headers={"Authorization": f"Bearer {secret}"}).post(address, body, format="json")
    assert refused.json()["errors"][0]["code"] == "needs_session"
