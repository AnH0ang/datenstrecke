from datenstrecke.server.domain.access.controllers.roles import SCOPES
from datenstrecke.server.domain.access.scopes import PRESET_ROLES, Scope


def test_the_preset_admin_holds_every_project_scope():
    assert "project:create" not in PRESET_ROLES["admin"][1]
    assert len(PRESET_ROLES["admin"][1]) == 27


def test_every_scope_says_where_it_counts():
    found = {item.scope: item for item in SCOPES}
    assert len(found) == len(Scope)
    assert (found["flow:run"].per_environment, found["flow:run"].instance_only) == (True, False)
    assert (found["role:write"].per_environment, found["role:write"].instance_only) == (False, True)
