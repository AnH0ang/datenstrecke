from importlib.metadata import version
from typing import Any

from django.conf import settings
from django.db.models import Sum

from datenstrecke.releases.selectors import release_newer
from datenstrecke.runs.models import Run, Snapshot


def system_get() -> dict[str, Any]:
    """The version of the installation, a newer one if there is any, and what it holds."""
    return {
        "version": version("datenstrecke"),
        "release": release_newer(),
        "store": settings.DATENSTRECKE_STORE.split("@")[-1],
        "snapshots": Snapshot.objects.count(),
        "bytes": Snapshot.objects.aggregate(bytes=Sum("size", default=0))["bytes"],
        "runs": Run.objects.count(),
    }
