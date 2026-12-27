from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import role_list, scope_list


def test_roles_of_the_instance_are_listed_on_request(roles):
    names = {role.name for role in role_list()}
    assert {"viewer", "admin"} <= names
    assert names.isdisjoint({"trigger", "instance-admin", "project-creator"})
    assert {role.name for role in role_list(instance=True)} - names == {"instance-admin", "project-creator"}


def test_every_scope_says_where_it_counts():
    found = {item["scope"]: item for item in scope_list()}
    assert len(found) == len(Scope)
    assert (found["flow:run"]["per_environment"], found["flow:run"]["instance_only"]) == (True, False)
    assert (found["role:write"]["per_environment"], found["role:write"]["instance_only"]) == (False, True)
