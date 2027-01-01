from datenstrecke.access.selectors.places import project_list_readable
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.tests.factories import UserFactory


def test_a_person_sees_projects_with_a_role(roles):
    user, mine, _ = UserFactory(), ProjectFactory(), ProjectFactory()
    BindingFactory(user=user, project=mine)
    assert list(project_list_readable(user=user)) == [mine]


def test_a_token_sees_its_own_project_only(owner):
    mine, other = ProjectFactory(), ProjectFactory()
    token, _ = token_create(owner=owner, project=mine, name="ci", scopes=["project:read"], days=5)
    assert set(project_list_readable(user=owner)) == {mine, other}
    assert list(project_list_readable(user=owner, token=token)) == [mine]
