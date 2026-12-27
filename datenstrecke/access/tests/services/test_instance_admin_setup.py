from datenstrecke.access.selectors import scopes_effective
from datenstrecke.access.services import instance_admin_setup
from datenstrecke.users.services import user_create


def test_the_administrator_is_made_and_kept(roles):
    made = instance_admin_setup(email="Boss@example.com", password="of-the-operator")
    assert "instance:admin" in scopes_effective(user=made, project="", environment="")
    before = made.password
    again = instance_admin_setup(email="boss@example.com", password="of-the-operator")
    assert (again, again.password) == (made, before)


def test_the_configured_password_wins(roles):
    early = user_create(email="boss@example.com", password="of-somebody-else")
    instance_admin_setup(email="boss@example.com", password="of-the-operator")
    early.refresh_from_db()
    assert early.check_password("of-the-operator")
