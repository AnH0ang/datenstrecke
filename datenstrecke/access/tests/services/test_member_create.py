import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from datenstrecke.access.models import Role
from datenstrecke.access.services import member_create
from datenstrecke.core.exceptions import ApplicationError, NotFoundError
from datenstrecke.users.models import User
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def add(shop, owner):
    def call(kind, principal, role="viewer", project=shop):
        return member_create(
            project=project,
            kind=kind,
            principal=principal,
            role=Role.objects.get(name=role),
            environments="all",
            actor=owner,
        )

    return call


@pytest.fixture
def provider(settings):
    settings.OIDC_SERVER_URL = "https://login.example.com"


def test_a_provider_makes_an_address_enough(add, provider):
    binding = add("person", "New@example.com")
    assert (binding.user.email, binding.user.has_usable_password()) == ("new@example.com", False)
    assert add("person", "new@example.com") == binding


def test_a_refused_role_leaves_no_account_behind(add, provider):
    with pytest.raises(ApplicationError, match="role of the instance"):
        add("person", "new@example.com", role="project-creator")
    assert not User.objects.filter(email="new@example.com").exists()


def test_a_group_is_named_before_anybody_of_it_signs_in(add):
    binding = add("group", "data-science")
    assert binding.group == Group.objects.get(name="data-science")
    assert add("group", str(binding.group.id)) == binding
    with pytest.raises(ValidationError):
        add("group", "x" * 151)


def test_ids_have_to_exist_and_to_match(add):
    person = UserFactory()
    assert add("person", str(person.id)).user == person
    with pytest.raises(NotFoundError):
        add("service", str(person.id))
