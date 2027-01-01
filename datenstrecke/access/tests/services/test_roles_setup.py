from datenstrecke.access.models import Role
from datenstrecke.access.scopes import PRESET_ROLES
from datenstrecke.access.services.roles import roles_setup


def test_preset_roles_follow_the_version(roles):
    Role.objects.filter(name="viewer").update(scopes=["*"])
    roles_setup()
    assert Role.objects.get(name="viewer").scopes == PRESET_ROLES["viewer"][1]
    assert Role.objects.filter(preset=True).count() == len(PRESET_ROLES)
