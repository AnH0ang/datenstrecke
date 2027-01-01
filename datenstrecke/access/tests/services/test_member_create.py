import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from datenstrecke.access.models import Role
from datenstrecke.access.services.members import member_create
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.core.exceptions import ApplicationError, NotFoundError
from datenstrecke.users.models import User
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def add(shop, owner):
    def call(kind, principal, role="viewer", project=shop, actor=owner, token=None):
        return member_create(
            project=project,
            kind=kind,
            principal=principal,
            role=Role.objects.get(name=role),
            environments="all",
            actor=actor,
            token=token,
        )

    return call


def test_an_address_is_enough(add):
    binding = add("person", "New@example.com")
    assert (binding.user.email, binding.user.has_usable_password()) == ("new@example.com", False)
    assert add("person", "new@example.com") == binding


def test_a_refused_role_leaves_no_account_behind(add):
    with pytest.raises(ApplicationError, match="role of an organization"):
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


def test_a_group_from_elsewhere_is_added_by_its_name_only(add, shop):
    lead, group = UserFactory(), Group.objects.create(name="hr")
    BindingFactory(user=lead, project=shop, role_name="admin")
    with pytest.raises(NotFoundError):
        add("group", str(group.id), actor=lead)
    assert not group.bindings.exists()
    assert add("group", "hr", actor=lead).group == group
    # It has a role in the project now, so the list shows it and its id counts.
    assert add("group", str(group.id), role="analyst", actor=lead).group == group


def test_an_administrator_adds_any_group_by_its_id_but_not_with_a_token(add, shop, owner):
    group = Group.objects.create(name="hr")
    token, _ = token_create(owner=owner, project=shop, name="ci", scopes=["*"], days=5)
    with pytest.raises(NotFoundError):
        add("group", str(group.id), token=token)
    assert add("group", str(group.id)).group == group
