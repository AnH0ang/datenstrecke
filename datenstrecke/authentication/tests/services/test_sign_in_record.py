import pytest

from datenstrecke.access.models import AuditEntry
from datenstrecke.authentication.services.accounts import sign_in_record
from datenstrecke.users.tests.factories import UserFactory


@pytest.mark.django_db
def test_a_sign_in_is_audited():
    user = UserFactory()
    sign_in_record(user=user)
    entry = AuditEntry.objects.get()
    assert (entry.principal, entry.operation, entry.outcome) == (user.email, "sign_in", "allowed")
