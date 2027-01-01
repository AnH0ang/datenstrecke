from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.tests.factories import UserFactory


def granted(user, scope, environment="", project="shop", token=None):
    return scope_granted(user=user, scope=scope, project=project, environment=environment, token=token)


def test_everything_is_denied_by_default(shop):
    assert not granted(UserFactory(), Scope.PROJECT_READ)


def test_a_binding_counts_only_in_its_environments(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="developer", project=shop, environments="dev")
    assert granted(user, Scope.FLOW_RUN, "work")
    assert not granted(user, Scope.FLOW_RUN, "prod")
    # These do not depend on the environment.
    assert granted(user, Scope.FLOW_WRITE)
    assert granted(user, Scope.FLOW_READ, "prod")


def test_a_binding_counts_only_in_its_project(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    assert not granted(user, Scope.PROJECT_READ, project="other")
    assert not granted(user, Scope.PROJECT_CREATE, project="")


def test_groups_bring_their_bindings(shop, django_user_model):
    from django.contrib.auth.models import Group

    user, group = UserFactory(), Group.objects.create(name="ml")
    BindingFactory(user=None, group=group, role_name="operator", project=shop, environments="prod")
    assert not granted(user, Scope.RUN_APPROVE, "prod")
    user.groups.add(group)
    assert granted(user, Scope.RUN_APPROVE, "prod")
