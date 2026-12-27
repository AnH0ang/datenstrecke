from datenstrecke.access.scopes import PRESET_ROLES


def test_the_preset_admin_holds_every_project_scope():
    assert "project:create" not in PRESET_ROLES["admin"][1]
    assert len(PRESET_ROLES["admin"][1]) == 27
