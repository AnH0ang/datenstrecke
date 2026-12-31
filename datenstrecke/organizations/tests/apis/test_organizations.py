import pytest
from django.urls import get_resolver, reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.api.base import BaseApi
from datenstrecke.organizations.models import Organization, UsageRecord
from datenstrecke.organizations.services.usage import usage_add
from datenstrecke.organizations.tests.factories import OrganizationFactory
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.projects import project_create
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def acme(roles):
    return OrganizationFactory(slug="acme", name="Acme")


@pytest.fixture
def admin(acme):
    """The administrator of Acme, who has nothing to do with the organisation of the shop."""
    user = UserFactory(first_name="Ada", email="ada@acme.test")
    BindingFactory(user=user, organization=acme, role_name="organization-admin")
    return user


def views(patterns, before=""):
    for pattern in patterns:
        route = before + str(pattern.pattern)
        if hasattr(pattern, "url_patterns"):
            yield from views(pattern.url_patterns, route)
        elif isinstance(getattr(pattern.callback, "cls", None), type) and issubclass(pattern.callback.cls, BaseApi):
            yield route, pattern.callback.cls


def test_no_operation_of_a_project_or_an_organization_answers_somebody_from_another_one(shop, admin, client_of):
    """Every address with a project or an organisation in it. Whoever adds one gets it checked here as well."""
    client, asked = client_of(admin), 0
    example = {"slug": "x", "str": "x", "path": "x", "uuid": "00000000-0000-7000-8000-000000000000", "int": "1"}
    for route, view in views(get_resolver().url_patterns):
        if view.public or ("<slug:project>" not in route and "<slug:organization>" not in route):
            continue
        address = route.replace("<slug:project>", "shop").replace("<slug:organization>", shop.organization.slug)
        for kind, value in example.items():
            while f"<{kind}:" in address:
                before, _, rest = address.partition(f"<{kind}:")
                address = f"{before}{value}{rest.partition('>')[2]}"
        method = "post" if hasattr(view, "post") else "get"
        answer = getattr(client, method)(f"/{address}?env=prod", {}, format="json" if method == "post" else None)
        # What somebody may do in a project is no secret about it: nothing.
        if view.__name__ == "ScopeListApi":
            assert answer.json() == {"prod": [], "dev": []}
            continue
        assert answer.status_code == 403, (address, view.__name__, answer.status_code, answer.content[:200])
        asked += 1
    assert asked > 100


def test_an_organization_sees_its_own_projects_only(shop, acme, admin, client_of):
    ours = project_create(slug="crm", actor=admin, organization=acme)
    client = client_of(admin)
    listed = client.get(reverse("api:projects:project-list")).json()["projects"]
    assert [(item["slug"], item["organization"]) for item in listed] == [("crm", "acme")]
    assert client.get(reverse("api:projects:project-get", args=["crm"])).json()["slug"] == ours.slug
    organizations = client.get(reverse("api:organizations:organization-list")).json()["organizations"]
    assert [(item["slug"], item["projects"], item["creates_projects"]) for item in organizations] == [("acme", 1, True)]


def test_two_organizations_can_have_a_project_with_the_same_name(shop, acme, admin, client_of):
    created = client_of(admin).post(reverse("api:projects:project-create"), {"slug": "shop"}, format="json").json()
    assert created["slug"].startswith("shop-")
    assert Project.objects.get(slug=created["slug"]).organization == acme
    # Inside of one, the name says which project is meant.
    BindingFactory(user=admin, organization=shop.organization, role_name="organization-member")
    body = {"slug": "shop", "organization": shop.organization.slug}
    refused = client_of(admin).post(reverse("api:projects:project-create"), body, format="json")
    assert refused.json()["errors"][0]["code"] == "unique"


def test_a_project_is_created_only_where_somebody_may(shop, acme, admin, client_of):
    address = reverse("api:projects:project-create")
    body = {"slug": "mine", "organization": shop.organization.slug}
    assert client_of(admin).post(address, body, format="json").status_code == 403
    assert client_of(UserFactory()).post(address, {"slug": "mine"}, format="json").status_code == 403


def test_a_member_of_an_organization_is_added_and_removed(acme, admin, client_of):
    client = client_of(admin)
    address = reverse("api:organizations:organization-member-list", args=["acme"])
    listed = client.get(address).json()
    role = next(item["id"] for item in listed["roles"] if item["name"] == "organization-member")
    # The administrator of the instance is no business of an organisation.
    assert [item["name"] for item in listed["principals"]] == ["Ada"]
    body = {"kind": "person", "principal": UserFactory(email="pat@acme.test").email, "role": role}
    added = client.post(reverse("api:organizations:organization-member-create", args=["acme"]), body, format="json")
    assert added.status_code == 200, added.content
    gone = reverse("api:organizations:organization-member-delete", args=["acme", added.json()["id"]])
    assert client.post(gone).json() == {"deleted": True}
    [last] = client.get(address).json()["bindings"]
    refused = client.post(reverse("api:organizations:organization-member-delete", args=["acme", last["id"]]))
    assert refused.json()["errors"][0]["code"] == "last_admin"


def test_only_the_operator_sets_limits(acme, admin, owner, client_of):
    address, body = reverse("api:organizations:organization-limits-set", args=["acme"]), {"projects": 2, "steps": 1}
    assert client_of(admin).post(address, body, format="json").status_code == 403
    assert client_of(owner).post(address, body, format="json").status_code == 200
    found = client_of(admin).get(reverse("api:organizations:organization-get", args=["acme"])).json()
    assert (found["limits"]["projects"], found["limits"]["steps"], found["limits"]["notebooks"]) == (2, 1, None)
    assert "organization:update" in found["scopes"]
    assert "instance:admin" not in found["scopes"]


def test_usage_outlives_its_project(shop, owner, client_of):
    usage_add(project=shop, kind=UsageRecord.Kind.STEP, detail="totals", seconds=90)
    usage_add(project=shop, kind=UsageRecord.Kind.TOKENS, amount=1200)
    for amount in (500, 300):
        usage_add(project=shop, kind=UsageRecord.Kind.STORAGE, amount=amount)
    slug = shop.organization.slug
    Project.objects.filter(id=shop.id).delete()
    address = reverse("api:organizations:organization-usage-get", args=[slug])
    [row] = client_of(owner).get(address).json()["projects"]
    assert row == {
        "project": "shop",
        "step_seconds": 90,
        "task_seconds": 0,
        "notebook_seconds": 0,
        "tokens": 1200,
        "stored": 500,
    }
    assert client_of(owner).get(address, {"month": "2026-01"}).json() == {"month": "2026-01", "projects": []}
    assert client_of(owner).get(address, {"month": "soon"}).status_code == 400


def test_the_operator_creates_moves_and_deletes(shop, owner, client_of, inline):
    client = client_of(owner)
    body = {"slug": "acme", "name": "Acme"}
    assert client.post(reverse("api:organizations:organization-create"), body, format="json").status_code == 200
    moved = client.post(
        reverse("api:organizations:project-move", args=["shop"]), {"organization": "acme"}, format="json"
    )
    assert moved.json() == {"slug": "shop", "organization": "acme"}
    gone = reverse("api:organizations:organization-delete", args=["acme"])
    assert client.post(gone).json()["errors"][0]["code"] == "has_projects"
    Project.objects.all().delete()
    assert client.post(gone).json() == {"deleted": True}
    assert Organization.objects.count() == 1
