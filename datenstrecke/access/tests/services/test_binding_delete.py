import pytest

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.services.bindings import binding_delete
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User
from datenstrecke.users.services import user_create
from datenstrecke.users.tests.factories import UserFactory


def test_the_last_administrator_stays(owner):
    with pytest.raises(ApplicationError, match="last instance administrator"):
        binding_delete(binding=RoleBinding.objects.get(user=owner, project=None))


def test_an_account_that_nobody_has_used_goes_with_its_last_role(shop):
    """It would keep the address from signing up."""
    person = user_create(email="new@example.com")
    first, last = (BindingFactory(user=person, project=shop, role_name=name) for name in ("viewer", "analyst"))
    binding_delete(binding=first)
    assert User.objects.filter(id=person.id).exists()
    binding_delete(binding=last)
    assert not User.objects.filter(id=person.id).exists()


def test_an_account_with_a_password_stays(shop):
    person = UserFactory(password="x")
    binding_delete(binding=BindingFactory(user=person, project=shop))
    assert User.objects.filter(id=person.id).exists()
