from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.projects.models import Project


def test_a_project_is_made_changed_and_deleted(server, owner, client_of):
    client = client_of(owner)
    made = client.post(reverse("api:projects:project-create"), {"slug": "new"}, format="json")
    assert (made.status_code, made.json()["slug"]) == (200, "new")
    settings = {"keep_days": 30, "remote_url": ""}
    changed = client.post(reverse("api:projects:project-update", args=["new"]), settings, format="json").json()
    assert changed["keep_days"] == 30
    address = reverse("api:projects:project-delete", args=["new"])
    assert client.post(address, {"confirm": "wrong"}, format="json").json()["errors"][0]["attr"] == "confirm"
    assert client.post(address, {"confirm": "new"}, format="json").json() == {"deleted": True}
    assert not Project.objects.exists()


def test_projects_are_listed_with_their_health(shop, owner, client_of):
    found = client_of(owner).get(reverse("api:projects:project-list")).json()["projects"]
    assert [project["slug"] for project in found] == ["shop"]
    assert found[0]["health"] == {"last_run": None, "failing_checks": 0, "waiting": 0}
    assert APIClient().get(reverse("api:projects:project-list")).status_code == 401


def test_branches_are_listed_with_their_environment(shop, owner, client_of):
    found = client_of(owner).get(reverse("api:projects:branch-list", args=["shop"])).json()["branches"]
    assert [(item["name"], item["environment"], item["protected"]) for item in found] == [
        ("main", "prod", True),
        ("work", "work", False),
    ]


def test_an_unknown_project_is_not_found(owner, client_of):
    missing = client_of(owner).get(reverse("api:projects:file-list", args=["nope"]))
    assert (missing.status_code, missing.json()["errors"][0]["code"]) == (404, "not_found")
