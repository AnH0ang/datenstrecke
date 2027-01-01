import pytest

from datenstrecke.access.models import Role
from datenstrecke.access.services.roles import role_delete, role_set
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.tests.factories import UserFactory


def test_a_role_is_deleted_once_nobody_holds_it(owner):
    role = role_set(actor=owner, name="lead", description="", scopes=["flow:read"])
    binding = BindingFactory(user=UserFactory(), role=role, project=None)
    with pytest.raises(ApplicationError, match="still in use"):
        role_delete(role=role)
    binding.delete()
    role_delete(role=role)
    assert not Role.objects.filter(name="lead").exists()


def test_preset_roles_stay(roles):
    with pytest.raises(ApplicationError, match="cannot be deleted"):
        role_delete(role=Role.objects.get(name="viewer"))
