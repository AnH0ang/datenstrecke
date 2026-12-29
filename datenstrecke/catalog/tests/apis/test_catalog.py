from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.services.projects import project_create


def test_a_token_finds_only_in_its_project(shop, owner):
    project_create(slug="bikes", actor=owner, template="bikeshare")
    address = reverse("api:catalog:catalog-search", query={"text": "stations"})
    client = APIClient()
    client.force_login(owner)
    assert {entry["project"] for entry in client.get(address).json()["entries"]} == {"bikes"}
    _, secret = token_create(owner=owner, project=shop, name="ci", scopes=["flow:read"], days=1)
    answer = APIClient().get(address, headers={"Authorization": f"Bearer {secret}"})
    assert answer.json() == {"entries": []}
