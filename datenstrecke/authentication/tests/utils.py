from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create, token_use
from datenstrecke.users.services import service_account_create


def service_sign_in(project, maker, name="ci"):
    """A service account as it comes with a token that `maker` has made."""
    account = service_account_create(project=project, name=name)
    BindingFactory(user=account, project=project, role_name="admin")
    _, secret = token_create(owner=account, project=project, name=name, scopes=["flow:write"], days=5, actor=maker)
    return token_use(secret=secret).user
