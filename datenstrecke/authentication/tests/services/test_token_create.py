import pytest

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.access.tests.factories import BindingFactory, RoleFactory
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.services.tokens import token_create, token_use
from datenstrecke.authentication.tests.utils import service_sign_in
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User
from datenstrecke.users.tests.factories import UserFactory


def granted(user, scope, environment="", project="shop", token=None):
    return scope_granted(user=user, scope=scope, project=project, environment=environment, token=token)


def test_a_token_narrows_its_owner(shop, owner):
    token, secret = token_create(owner=owner, project=shop, name="ci", scopes=["run:read", "flow:*"], days=5)
    assert secret.startswith("dst_")
    assert secret not in token.digest
    assert token_use(secret=secret) == token
    assert granted(owner, Scope.FLOW_RUN, "prod", token=token)
    assert not granted(owner, Scope.MODEL_PROMOTE, "prod", token=token)
    assert not granted(owner, Scope.FLOW_READ, project="other", token=token)


def test_a_token_cannot_hold_more_than_its_owner(shop):
    user = UserFactory()
    BindingFactory(user=user, role_name="viewer", project=shop)
    with pytest.raises(ApplicationError, match="does not hold flow:write"):
        token_create(owner=user, project=shop, name="x", scopes=["flow:write"], days=5)


def test_nobody_reaches_more_through_a_service_account(shop, owner):
    """Whoever makes a token for it can use the token."""
    account = service_sign_in(shop, owner)
    lead = UserFactory()
    BindingFactory(user=lead, role=RoleFactory(scopes=["token:write", "run:read"]), project=shop)
    BindingFactory(user=lead, role=RoleFactory(scopes=["flow:run"]), project=shop, environments="dev")
    values = {"owner": account, "project": shop, "name": "x", "days": 5}
    assert token_create(**values, scopes=["run:read"], actor=lead)
    # The account has `flow:run` for `prod` as well.
    for scope in ("connection:write", "flow:run"):
        with pytest.raises(ApplicationError, match=f"You do not hold {scope} wherever ci does"):
            token_create(**values, scopes=[scope], actor=lead)
    small, _ = token_create(owner=owner, project=shop, name="small", scopes=["token:write", "run:read"], days=5)
    assert token_create(**values, scopes=["run:read"], actor=owner, token=small)
    with pytest.raises(ApplicationError, match="You do not hold flow:read"):
        token_create(**values, scopes=["flow:read"], actor=owner, token=small)


def test_a_service_token_knows_who_made_it(shop, owner):
    account = service_sign_in(shop, owner)
    assert account.token_maker == owner
    # Also a token that was made with another one.
    assert service_sign_in(shop, account, name="second").token_maker == owner


def test_a_token_from_before_the_maker_was_recorded_names_nobody(shop, owner):
    account = service_sign_in(shop, owner)
    Token.objects.update(created_by=None)
    old = User.objects.get(id=account.id)
    assert service_sign_in(shop, old, name="second").token_maker is None
