import pytest
from django.core.exceptions import ValidationError

from datenstrecke.authentication.services.accounts import account_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User

VALUES = {"name": "Pat Doe", "email": "pat@example.com", "password": "correct-horse-battery"}

pytestmark = pytest.mark.django_db


def test_anybody_can_sign_up_where_there_is_no_provider():
    assert account_create(**VALUES).check_password(VALUES["password"])
    with pytest.raises(ValidationError):
        account_create(**{**VALUES, "email": "other@example.com", "password": "password"})
    assert User.objects.count() == 1


@pytest.mark.parametrize("password", ["pat@example.com", "patricia-doe"])
def test_a_password_is_not_the_name_or_the_address(password):
    with pytest.raises(ValidationError, match="too similar"):
        account_create(name="Patricia Doe", email="pat@example.com", password=password)


def test_the_switch_closes_it(settings):
    settings.DATENSTRECKE_SIGN_UP = False
    with pytest.raises(ApplicationError, match="Nobody can sign up here"):
        account_create(**VALUES)


def test_the_rule_holds_without_the_endpoint(providers):
    with pytest.raises(ApplicationError, match="Nobody can sign up here"):
        account_create(**VALUES)
