import pytest

from datenstrecke.access.models import Role
from datenstrecke.access.services import role_set
from datenstrecke.core.exceptions import ApplicationError


def test_preset_roles_cannot_be_edited(shop, owner):
    with pytest.raises(ApplicationError, match="Preset"):
        role_set(actor=owner, role=Role.objects.get(name="viewer"), name="viewer", description="", scopes=["*"])
