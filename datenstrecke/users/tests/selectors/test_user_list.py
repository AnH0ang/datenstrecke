import pytest

from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.selectors import user_list
from datenstrecke.users.services import service_account_create
from datenstrecke.users.tests.factories import UserFactory


@pytest.mark.django_db
def test_only_people_who_can_sign_in():
    second, first = UserFactory(email="b@example.com"), UserFactory(email="a@example.com")
    UserFactory(is_active=False)
    service_account_create(project=ProjectFactory(), name="ci")
    assert list(user_list()) == [first, second]
