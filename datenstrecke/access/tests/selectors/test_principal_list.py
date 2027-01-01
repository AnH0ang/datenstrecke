from django.contrib.auth.models import Group

from datenstrecke.access.selectors.principals import principal_list
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import service_account_create
from datenstrecke.users.tests.factories import UserFactory


def test_an_administrator_of_the_instance_picks_from_everybody(owner):
    UserFactory(first_name="Pat", email="pat@example.com")
    UserFactory(first_name="Gone", is_active=False)
    Group.objects.create(name="ml")
    project = ProjectFactory()
    service_account_create(project=project, name="ci")
    service_account_create(project=ProjectFactory(), name="elsewhere")
    found = [(item["kind"], item["name"]) for item in principal_list(project=project, user=owner)]
    assert found == [("person", "Olga"), ("person", "Pat"), ("group", "ml"), ("service", "ci")]
    assert len(principal_list(project=None, user=owner)) == 3


def test_anybody_else_picks_from_the_members_of_the_project(owner):
    lead, project = UserFactory(first_name="Lea"), ProjectFactory()
    BindingFactory(user=lead, project=project, role_name="admin")
    BindingFactory(user=lead, project=project, role_name="viewer")
    BindingFactory(group=Group.objects.create(name="ml"), project=project)
    service_account_create(project=project, name="ci")
    # An account without a role, one with a role elsewhere, and a group elsewhere.
    UserFactory(first_name="Pat")
    BindingFactory(user=UserFactory(first_name="Sam"), project=ProjectFactory())
    BindingFactory(group=Group.objects.create(name="hr"), project=ProjectFactory())
    found = [(item["kind"], item["name"]) for item in principal_list(project=project, user=lead)]
    assert found == [("person", "Lea"), ("group", "ml"), ("service", "ci")]


def test_a_token_of_an_administrator_picks_from_the_members_of_its_project(owner):
    project = ProjectFactory()
    UserFactory(first_name="Pat")
    token, _ = token_create(owner=owner, project=project, name="ci", scopes=["*"], days=5)
    assert principal_list(project=project, user=owner, token=token) == []
