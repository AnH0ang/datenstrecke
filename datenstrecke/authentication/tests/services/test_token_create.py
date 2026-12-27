import pytest

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services import token_create, token_use
from datenstrecke.core.exceptions import ApplicationError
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
