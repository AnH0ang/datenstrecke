import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.runs.models import Pool
from datenstrecke.runs.services.pools import pool_delete, pool_set, pools_setup

pytestmark = pytest.mark.django_db


def test_a_pool_is_described_and_deleted():
    pool = pool_set(name="highmem", description="")
    assert pool_set(name="highmem", description="Big ones") == pool
    pool_delete(pool=Pool.objects.get(description="Big ones"))
    assert not Pool.objects.exists()


def test_built_in_pools_stay():
    pools_setup()
    pools_setup()
    assert set(Pool.objects.values_list("name", flat=True)) == {"default", "interactive"}
    with pytest.raises(ApplicationError, match="needs this pool"):
        pool_delete(pool=Pool.objects.get(name="default"))
