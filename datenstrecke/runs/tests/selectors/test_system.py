import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.runs.selectors.pools import pool_list
from datenstrecke.runs.selectors.system import system_get
from datenstrecke.runs.services.pools import pool_set, pools_setup
from datenstrecke.runs.tests.factories import RunFactory, SnapshotFactory

pytestmark = pytest.mark.django_db


def test_pools_are_listed_also_when_they_cannot_be_asked(monkeypatch):
    pools_setup()
    pool_set(name="highmem", description="Big ones")

    def pool_workers(pool):
        if pool == "highmem":
            raise ApplicationError("Offline", code="temporal_offline")
        return [{"identity": "w1", "seen_at": ""}]

    monkeypatch.setattr(temporal, "pool_workers", pool_workers)
    found = {pool["name"]: (pool["reachable"], len(pool["workers"])) for pool in pool_list()}
    assert found == {"default": (True, 1), "highmem": (False, 0), "interactive": (True, 1)}


def test_the_system_counts_what_it_holds(settings):
    settings.DATENSTRECKE_STORE = "s3://key:secret@bucket/store"
    SnapshotFactory(size=10)
    RunFactory()
    found = system_get()
    assert (found["snapshots"], found["bytes"], found["runs"], found["store"]) == (1, 10, 1, "bucket/store")
