from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.access.models import AuditEntry, Role, RoleBinding
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.projects.models import Project
from datenstrecke.users.tests.factories import UserFactory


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


def test_copying_takes_scopes_in_both_places(shop, client_of):
    user = UserFactory()

    def copy(slug, **values):
        address = reverse("api:projects:project-copy", args=["shop"])
        answer = client_of(user).post(address, {"slug": slug, **values}, format="json")
        return answer.status_code, answer.json().get("errors", [{}])[0].get("detail")

    BindingFactory(user=user, role_name="project-creator")
    assert copy("one") == (403, "Missing scope flow:read")
    BindingFactory(user=user, role_name="viewer", project=shop)
    assert copy("one") == (200, None)
    # Whoever makes a copy can read everything in it.
    assert copy("two", data=True) == (403, "Missing scope dataset:export")
    BindingFactory(user=user, role_name="developer", project=shop, environments="dev")
    assert copy("two", data=True) == (403, "Missing scope dataset:export")
    BindingFactory(user=user, role_name="developer", project=shop, environments="prod")
    assert copy("two", data=True) == (200, None)
    assert copy("two")[0] == 400
    assert AuditEntry.objects.filter(operation="project_copy", project="shop", outcome="allowed").count() == 2


def test_a_role_in_a_project_creates_no_other_one(shop, client_of):
    user, role = UserFactory(), Role.objects.create(name="everything here", scopes=["project:*", "flow:*", "conn*"])
    RoleBinding.objects.create(user=user, role=role, project=shop, environments="all")
    refused = client_of(user).post(reverse("api:projects:project-copy", args=["shop"]), {"slug": "x"}, format="json")
    assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope project:create")
    assert Project.objects.count() == 1
