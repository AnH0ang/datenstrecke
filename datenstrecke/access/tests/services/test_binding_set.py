from contextlib import nullcontext

import pytest

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.services.bindings import binding_set
from datenstrecke.access.services.roles import role_set
from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.authentication.services.tokens import token_create
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.services import service_account_create
from datenstrecke.users.tests.factories import UserFactory


def test_a_caller_grants_only_what_the_caller_holds(shop):
    lead = UserFactory()
    role = role_set(
        actor=RoleBinding.objects.first().user, name="lead", description="", scopes=["member:write", "flow:read"]
    )
    BindingFactory(user=lead, role=role, project=shop)
    viewer, admin = Role.objects.get(name="viewer"), Role.objects.get(name="admin")
    with pytest.raises(ApplicationError, match="so you cannot grant it"):
        binding_set(role=admin, project=shop, environments="all", actor=lead, user=lead)
    with pytest.raises(ApplicationError):
        binding_set(role=viewer, project=shop, environments="all", actor=lead, user=lead)


def test_a_pattern_counts_where_its_scopes_do(shop):
    """`dataset:*` on branches is no reason to give it for `prod`."""
    lead = UserFactory()
    role = RoleFactory(scopes=["dataset:*", "member:*"])
    BindingFactory(user=lead, role=role, project=shop, environments="dev")
    values = {"project": shop, "actor": lead, "user": UserFactory()}
    for environments in ("prod", "all"):
        with pytest.raises(ApplicationError, match=r"You do not hold dataset:\*"):
            binding_set(role=role, environments=environments, **values)
    assert binding_set(role=role, environments="dev", **values)
    # These scopes are the same everywhere.
    assert binding_set(role=RoleFactory(scopes=["member:*"]), environments="prod", **values)


def test_a_pattern_is_more_than_its_scopes(shop):
    """It also takes in the ones that a later version adds."""
    lead = UserFactory()
    BindingFactory(user=lead, project=shop, role_name="admin")
    with pytest.raises(ApplicationError, match=r"You do not hold dataset:\*"):
        binding_set(
            role=RoleFactory(scopes=["dataset:*"]), project=shop, environments="all", actor=lead, user=UserFactory()
        )


@pytest.mark.parametrize(
    ("scopes", "role", "error"),
    [
        (["member:write"], ["flow:read"], "flow:read"),
        (["member:write", "flow:read"], ["flow:*"], r"flow:\*"),
        (["member:write", "flow:*"], ["flow:*", "flow:run"], None),
    ],
)
def test_a_token_gives_no_more_than_it_holds(shop, owner, scopes, role, error):
    token, _ = token_create(owner=owner, project=shop, name="ci", scopes=scopes, days=5)
    values = {"environments": "all", "actor": owner, "token": token, "user": UserFactory()}
    outcome = pytest.raises(ApplicationError, match=f"You do not hold {error}") if error else nullcontext()
    with outcome:
        binding_set(role=RoleFactory(scopes=role), project=shop, **values)
    # It counts in its own project only.
    for elsewhere in (None, ProjectFactory()):
        with pytest.raises(ApplicationError, match="You do not hold"):
            binding_set(role=RoleFactory(scopes=scopes), project=elsewhere, **values)


def test_a_role_of_the_instance_stays_off_projects(shop, owner):
    role = Role.objects.get(name="instance-admin")
    for place in ({"project": shop}, {"project": None, "organization": shop.organization}):
        with pytest.raises(ApplicationError, match="is a role of the instance"):
            binding_set(role=role, **place, environments="all", actor=owner, user=UserFactory())
    assert binding_set(role=role, project=None, environments="all", actor=owner, user=UserFactory()).project is None


def test_a_role_of_an_organization_stays_off_projects(shop, owner):
    role = Role.objects.get(name="organization-member")
    with pytest.raises(ApplicationError, match="is a role of an organization"):
        binding_set(role=role, project=shop, environments="all", actor=owner, user=UserFactory())


def test_a_service_account_stays_in_its_project(shop, owner):
    account = service_account_create(project=ProjectFactory(), name="ci")
    with pytest.raises(ApplicationError, match="belongs to one project"):
        binding_set(role=Role.objects.get(name="viewer"), project=shop, environments="all", actor=owner, user=account)


def test_the_same_binding_is_made_once(shop, owner):
    values = {"role": Role.objects.get(name="viewer"), "project": shop, "environments": "dev", "actor": owner}
    person = UserFactory()
    assert binding_set(**values, user=person) == binding_set(**values, user=person)
