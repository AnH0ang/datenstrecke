import pytest

from datenstrecke.access.models import RoleBinding
from datenstrecke.access.services import binding_delete
from datenstrecke.core.exceptions import ApplicationError


def test_the_last_administrator_stays(owner):
    with pytest.raises(ApplicationError, match="last instance administrator"):
        binding_delete(binding=RoleBinding.objects.get(user=owner, project=None))
