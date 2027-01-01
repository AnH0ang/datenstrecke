import pytest

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.services.organizations import organization_member_delete
from datenstrecke.organizations.tests.factories import OrganizationFactory
from datenstrecke.users.tests.factories import UserFactory


@pytest.mark.parametrize("scope", ["organization:update", "organization:*", "*"])
def test_the_last_administrator_stays_whatever_the_role_is_made_of(db, scope):
    organization, role = OrganizationFactory(), RoleFactory(scopes=[scope])
    first, last = (BindingFactory(user=UserFactory(), role=role, organization=organization) for _ in range(2))
    organization_member_delete(binding=first)
    with pytest.raises(ApplicationError) as error:
        organization_member_delete(binding=last)
    assert error.value.code == "last_admin"
    assert RoleBinding.objects.get(organization=organization) == last
