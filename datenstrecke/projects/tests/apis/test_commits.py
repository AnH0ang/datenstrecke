from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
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
