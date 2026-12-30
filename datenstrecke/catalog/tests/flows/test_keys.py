"""The key of a project that does not exist, but that another one shares with or reads from."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.catalog.tests.utils import READS, commit, shared
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.copies import project_copy
from datenstrecke.projects.services.projects import project_create, project_delete
from datenstrecke.runs.tests.utils import edit
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def stranger(shop, owner):
    """Somebody who may create projects, and who has one."""
    user = UserFactory()
    BindingFactory(user=user, role_name="project-creator")
    project_create(slug="own", actor=user)
    return user


def test_nobody_gets_in_by_the_key_of_a_project_that_is_gone(shop, stranger, owner, client_of):
    """The answer is the one about a key that is in use, so it tells nobody who shares with whom."""
    shared("shop", "totals", "[finance]")
    project_create(slug="finance", actor=owner)
    client = client_of(stranger)
    create, copy = reverse("api:projects:project-create"), reverse("api:projects:project-copy", args=["own"])
    asked = [(create, {"slug": "finance"}), (copy, {"slug": "finance"})]
    before = [client.post(address, body, format="json") for address, body in asked]
    project_delete(project=Project.objects.get(slug="finance"))
    after = [client.post(address, body, format="json") for address, body in asked]
    assert [answer.status_code for answer in (*before, *after)] == [400] * 4
    assert [answer.json() for answer in after] == [answer.json() for answer in before]
    assert "already exists" in after[0].json()["errors"][0]["detail"]
    assert client_of(owner).post(create, {"slug": "finance"}, format="json").status_code == 200


def test_nobody_puts_data_into_the_place_that_others_read(shop, stranger, owner):
    """`own` reads from `sales`, which was never there or is gone."""
    commit("own", READS.replace("shop/totals", "sales/totals"))
    for actor in (stranger, UserFactory()):
        with pytest.raises(ValidationError, match="already exists"):
            project_create(slug="sales", actor=actor)
        with pytest.raises(ValidationError, match="already exists"):
            project_copy(source=shop, slug="sales", description="", data=False, actor=actor)
    assert project_create(slug="other", actor=stranger).slug == "other"
    assert project_create(slug="sales", actor=owner).slug == "sales"


def test_only_who_publishes_hears_that_a_project_does_not_exist(shop, owner, client_of, inline):
    names = "  totals:\n    shared: [finanze, other]\n"
    edit(shop, owner, "  totals:\n", names)
    project_create(slug="other", actor=owner)
    reader = UserFactory()
    BindingFactory(user=reader, role=RoleFactory(scopes=["*:read"]), project=shop)
    contract = reverse("api:runs:contract-get", args=["shop"], query={"branch": "work"})
    check = reverse("api:flows:check-run", args=["shop"], query={"env": "work"})
    for answer in (client_of(reader).get(contract), client_of(reader).post(check, {}, format="json")):
        assert (answer.status_code, "finanze" in answer.content.decode()) == (200, False)
    publish = reverse("api:runs:branch-publish", args=["shop"])
    assert client_of(reader).post(publish, {"branch": "work"}, format="json").status_code == 403
    answer = client_of(owner).post(publish, {"branch": "work"}, format="json").json()
    assert (answer["missing"], answer["run"]) == (["finanze"], None)
