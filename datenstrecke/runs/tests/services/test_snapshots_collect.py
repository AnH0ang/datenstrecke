from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.runs.models import Snapshot
from datenstrecke.runs.services.snapshots import snapshots_collect
from datenstrecke.runs.tests.utils import build, edit

pytestmark = pytest.mark.django_db


def test_retention_keeps_what_is_used(shop, owner, inline):
    shop.keep_snapshots, shop.keep_days = 1, 7
    shop.save()
    build(shop, owner, inline)
    for name in ("MAX", "MIN", "AVG"):
        edit(shop, owner, {"MAX": "SUM", "MIN": "MAX", "AVG": "MIN"}[name] + "(amount)", f"{name}(amount)")
        build(shop, owner, inline)
    assert snapshots_collect(project=shop) == 0
    later = timezone.now() + timedelta(days=8)
    assert snapshots_collect(project=shop, now=later) == 6
    assert Snapshot.objects.filter(node="totals").count() == 1
    assert not build(shop, owner, inline).nodes.exclude(status__in=["reused", "inlined"]).exists()
