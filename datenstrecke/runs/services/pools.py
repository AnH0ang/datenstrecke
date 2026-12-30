from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.runs.models import Pool

BUILT_IN_POOLS = {temporal.DEFAULT: "Builds", temporal.INTERACTIVE: "Previews, checks and notebooks"}


def pools_setup() -> None:
    for name, description in BUILT_IN_POOLS.items():
        Pool.objects.get_or_create(name=name, defaults={"description": description})


@transaction.atomic
def pool_set(*, name: str, description: str) -> Pool:
    pool = Pool.objects.filter(name=name).first() or Pool(name=name)
    pool.description = description
    pool.full_clean()
    pool.save()
    return pool


def pool_delete(*, pool: Pool) -> None:
    if pool.name in BUILT_IN_POOLS:
        raise ApplicationError(_("Every installation needs this pool"), code="built_in_pool")
    pool.delete()
