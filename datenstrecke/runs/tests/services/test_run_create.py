import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.runs.services.runs import run_create

pytestmark = pytest.mark.django_db


def test_unknown_targets_and_parameters_are_refused(shop, owner):
    with pytest.raises(ApplicationError, match="No dataset, transform or flow nope"):
        run_create(project=shop, environment="work", actor=owner, targets=["nope"])
