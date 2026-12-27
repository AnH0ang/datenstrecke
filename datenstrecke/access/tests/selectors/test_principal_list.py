from django.contrib.auth.models import Group

from datenstrecke.access.selectors import principal_list
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import service_account_create
from datenstrecke.users.tests.factories import UserFactory


def test_everybody_who_can_get_a_role(db):
    UserFactory(first_name="Pat", email="pat@example.com")
    UserFactory(first_name="Gone", is_active=False)
    Group.objects.create(name="ml")
    project = ProjectFactory()
    service_account_create(project=project, name="ci")
    service_account_create(project=ProjectFactory(), name="elsewhere")
    found = [(item["kind"], item["name"]) for item in principal_list(project=project)]
    assert found == [("person", "Pat"), ("group", "ml"), ("service", "ci")]
    assert len(principal_list(project=None)) == 2
