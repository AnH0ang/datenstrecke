import pytest

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.authentication.services.tokens import token_create, token_use
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.selectors import service_account_list
from datenstrecke.users.services import service_account_create, service_account_delete


def test_an_account_loses_everything_but_its_row(roles):
    project = ProjectFactory()
    account = service_account_create(project=project, name="Nightly CI")
    BindingFactory(user=account, project=project)
    _, secret = token_create(owner=account, project=project, name="ci", scopes=["run:read"], days=5)
    service_account_delete(user=account)
    account.refresh_from_db()
    assert (account.is_active, account.bindings.count(), account.tokens.count()) == (False, 0, 0)
    assert token_use(secret=secret) is None
    assert not service_account_list(project=project).exists()


def test_the_account_of_the_triggers_stays(db):
    account = service_account_create(project=ProjectFactory(), name="trigger")
    with pytest.raises(ApplicationError, match="Triggers need this account"):
        service_account_delete(user=account)
    account.refresh_from_db()
    assert account.is_active
