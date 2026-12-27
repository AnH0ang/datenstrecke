from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.conftest import FLOW
from datenstrecke.projects.tests.utils import save
from datenstrecke.users.tests.factories import UserFactory


def test_code_needs_its_own_scope(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="analyst", project=shop, environments="dev")
    body = {"branch": "work", "files": [{"path": "steps/a.py", "content": "x = 1\n"}]}
    response = client_of(user).post(reverse("api:projects:commit-create", args=["shop"]), body, format="json")
    assert response.json()["errors"][0]["detail"] == "Missing scope code:write"
    body["files"] = [{"path": "flows/new.yaml", "content": "transforms: {}\n"}]
    assert (
        client_of(user).post(reverse("api:projects:commit-create", args=["shop"]), body, format="json").status_code
        == 200
    )


def test_undoing_code_needs_the_same_scope(shop, owner, client_of):
    code = save(shop, owner, "x = 1\n", path="steps/a.py", base=None).commit
    flow = save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)")).commit
    user = UserFactory()
    BindingFactory(user=user, role_name="analyst", project=shop, environments="dev")
    address = reverse("api:projects:commit-revert", args=["shop"])
    refused = client_of(user).post(address, {"branch": "work", "commit": code}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope code:write")
    assert client_of(user).post(address, {"branch": "work", "commit": flow}, format="json").status_code == 200
    assert client_of(owner).post(address, {"branch": "work", "commit": code}, format="json").status_code == 200
