import pytest
from django.core.exceptions import ValidationError

from datenstrecke.users.services import user_create

pytestmark = pytest.mark.django_db


def test_an_address_is_enough():
    user = user_create(email="Pat@Example.com")
    assert (user.username, user.email, user.has_usable_password()) == ("pat@example.com", "pat@example.com", False)


def test_a_name_is_split():
    user = user_create(email="pat@example.com", name="Pat van Doe", password="correct-horse")
    assert (user.first_name, user.last_name, user.label) == ("Pat", "van Doe", "Pat van Doe")
    assert user.check_password("correct-horse")


def test_an_address_has_one_account():
    user_create(email="pat@example.com")
    with pytest.raises(ValidationError):
        user_create(email="PAT@example.com")
