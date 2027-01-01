import pytest

from datenstrecke.access.models import Role
from datenstrecke.access.services.roles import role_set
from datenstrecke.core.exceptions import ApplicationError


def test_preset_roles_cannot_be_edited(shop, owner):
    with pytest.raises(ApplicationError, match="Preset"):
        role_set(actor=owner, role=Role.objects.get(name="viewer"), name="viewer", description="", scopes=["*"])


def test_unknown_scopes_are_refused(owner):
    with pytest.raises(ApplicationError, match="Unknown scope flow:fly"):
        role_set(actor=owner, name="pilot", description="", scopes=["flow:fly"])


def test_a_custom_role_can_be_changed(owner):
    role = role_set(actor=owner, name="lead", description="", scopes=["flow:read"])
    changed = role_set(actor=owner, role=role, name="lead", description="Leads", scopes=["flow:*"])
    changed.refresh_from_db()
    assert (changed.id, changed.description, changed.scopes) == (role.id, "Leads", ["flow:*"])
