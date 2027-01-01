import pytest
from django.contrib.auth.models import Group

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import project_list_granted
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.projects.models import Project
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def people(roles):
    """Everything that a permission can depend on: the role, its place, its environments, groups and the account."""
    first, second, _ = ProjectFactory(), ProjectFactory(), ProjectFactory()
    direct, member, everywhere, gone = UserFactory(), UserFactory(), UserFactory(), UserFactory(is_active=False)
    BindingFactory(user=direct, project=first, role_name="viewer", environments="dev")
    BindingFactory(user=direct, project=second, role_name="trigger")
    team = Group.objects.create(name="team")
    member.groups.add(team)
    BindingFactory(user=None, group=team, project=second, role_name="operator", environments="prod")
    BindingFactory(user=everywhere, project=None, role_name="instance-admin")
    BindingFactory(user=gone, project=None, role_name="instance-admin")
    return [direct, member, everywhere, gone, UserFactory()]


def test_it_agrees_with_the_check_of_one_project(people):
    for user in people:
        for scope in Scope:
            for environment in ("", "prod", "work"):
                values = {"user": user, "scope": scope, "environment": environment}
                one_by_one = {item for item in Project.objects.all() if scope_granted(**values, project=item.slug)}
                assert set(project_list_granted(**values)) == one_by_one, values


def test_a_token_needs_the_scope_as_well(owner):
    project, _ = ProjectFactory(), ProjectFactory()
    token, _ = token_create(owner=owner, project=project, name="ci", scopes=["run:read"], days=5)
    assert list(project_list_granted(user=owner, scope=Scope.RUN_READ, environment="prod", token=token)) == [project]
    assert not project_list_granted(user=owner, scope=Scope.PROJECT_READ, token=token)


def test_more_projects_need_no_more_queries(people, django_assert_num_queries):
    ProjectFactory.create_batch(5)
    with django_assert_num_queries(2):
        list(project_list_granted(user=people[0], scope=Scope.PROJECT_READ))
