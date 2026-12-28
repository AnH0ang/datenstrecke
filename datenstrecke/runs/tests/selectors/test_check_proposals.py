import pytest
from django.urls import reverse

from datenstrecke.runs.selectors.checks import check_proposals
from datenstrecke.runs.tests.utils import build

pytestmark = pytest.mark.django_db


def test_checks_are_proposed_from_the_current_snapshot(shop, owner, inline, client_of):
    assert check_proposals(project=shop, environment="work", node="totals") == []
    build(shop, owner, inline)
    address = reverse("api:runs:check-proposal-list", args=["shop", "totals"], query={"env": "work"})
    found = client_of(owner).get(address).json()["proposals"]
    assert found[:2] == [
        {
            "title": "kind is unique",
            "reason": "A value of its own in each of 2 rows",
            "check": {"unique": ["kind"]},
        },
        {
            "title": "No nulls in kind, amount",
            "reason": "No null in 2 rows",
            "check": {"not_null": ["kind", "amount"]},
        },
    ]
    assert check_proposals(project=shop, environment="prod", node="totals") == []
