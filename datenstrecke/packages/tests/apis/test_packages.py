from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.packages.services.changes import package_set
from datenstrecke.packages.tests.factories import PackageChangeFactory
from datenstrecke.users.tests.factories import UserFactory


def test_the_packages_are_listed_with_the_last_change(packed, change, owner, client_of):
    done = change(package_set, name="tiny", extras=[], version="")
    address = reverse("api:packages:package-list", args=["shop"], query={"ref": "work"})
    found = client_of(owner).get(address).json()
    assert (found["python"], found["locked"], found["commit"]) == (">=3.12", True, done.commit)
    assert [(item["name"], item["direct"], item["locked"], item["needed_by"]) for item in found["packages"]] == [
        ("base", True, "1.0", []),
        ("tiny", True, "2.0", []),
        ("helper", False, "1.0", ["tiny"]),
    ]
    assert (found["change"]["id"], found["change"]["status"]) == (str(done.id), "done")
    assert (found["change"]["actor"], found["change"]["active"]) == ("Olga", False)


def test_a_project_without_a_lockfile_says_so(packed, owner, client_of):
    address = reverse("api:packages:package-list", args=["shop"], query={"ref": "work"})
    found = client_of(owner).get(address).json()
    assert (found["locked"], found["change"]) == (False, None)
    assert [(item["name"], item["locked"]) for item in found["packages"]] == [("base", "")]


def test_packages_need_the_scope_for_code(packed, worker, client_of):
    analyst, developer = UserFactory(), UserFactory()
    BindingFactory(user=analyst, role_name="analyst", project=packed, environments="dev")
    BindingFactory(user=developer, role_name="developer", project=packed, environments="dev")
    for name, body in [("package-set", {"name": "tiny"}), ("package-remove", {"name": "base"})]:
        address = reverse(f"api:packages:{name}", args=["shop"])
        refused = client_of(analyst).post(address, {"branch": "work", **body}, format="json")
        assert (refused.status_code, refused.json()["errors"][0]["detail"]) == (403, "Missing scope code:write")
    address = reverse("api:packages:package-set", args=["shop"])
    started = client_of(developer).post(address, {"branch": "work", "name": "tiny"}, format="json")
    assert started.status_code == 200
    # Everybody who can read the project sees how far it is.
    address = reverse("api:packages:package-change-get", args=["shop", started.json()["id"]])
    found = client_of(analyst).get(address).json()
    assert (found["requirement"], found["status"], found["active"]) == ("tiny", "queued", True)


def test_a_change_of_another_project_is_not_found(packed, owner, client_of):
    address = reverse("api:packages:package-change-get", args=["shop", PackageChangeFactory().id])
    assert client_of(owner).get(address).status_code == 404
