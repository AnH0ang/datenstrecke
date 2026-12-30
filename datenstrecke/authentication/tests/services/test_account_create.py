import pytest
from django.core import signing
from django.core.exceptions import ValidationError

from datenstrecke.authentication.services.sign_ups import SALT, account_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User

PASSWORD = "correct-horse-battery"

pytestmark = pytest.mark.django_db


@pytest.fixture
def values(roles):
    return {"secret": signing.dumps("pat@example.com", salt=SALT), "name": "Patricia Doe", "password": PASSWORD}


@pytest.mark.parametrize("password", ["pat@example.com", "patricia-doe"])
def test_a_password_is_not_the_name_or_the_address(values, password):
    with pytest.raises(ValidationError, match="too similar"):
        account_create(**{**values, "password": password})
    assert not User.objects.exists()


def test_the_rule_holds_without_the_endpoint(values, providers):
    with pytest.raises(ApplicationError, match="Nobody can sign up here"):
        account_create(**values)


def test_the_password_of_a_sign_up_counts_as_never_changed(values):
    """The one that the operator sets for the first administrator wins over it."""
    assert account_create(**values).password_changed_at is None
