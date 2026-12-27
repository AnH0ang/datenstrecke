import pytest
from django.core.exceptions import ValidationError

from datenstrecke.authentication.services import account_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User

VALUES = {"name": "Pat Doe", "email": "pat@example.com", "password": "correct-horse-battery"}

pytestmark = pytest.mark.django_db


def test_anybody_can_sign_up_where_there_is_no_provider(settings):
    settings.OIDC_SERVER_URL = ""
    assert account_create(**VALUES).check_password(VALUES["password"])
    with pytest.raises(ValidationError):
        account_create(**{**VALUES, "email": "other@example.com", "password": "password"})
    assert User.objects.count() == 1


def test_the_rule_holds_without_the_endpoint(settings):
    settings.OIDC_SERVER_URL = "https://login.example.com"
    with pytest.raises(ApplicationError, match="identity provider"):
        account_create(**VALUES)
