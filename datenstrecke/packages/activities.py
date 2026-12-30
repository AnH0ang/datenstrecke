from collections.abc import Callable

from temporalio import activity

from datenstrecke.packages import services
from datenstrecke.runs.activities import beat


@activity.defn
def package_change_execute(change_id: str) -> str:
    return services.package_change_execute(change_id=change_id, beat=beat)


@activity.defn
def package_change_fail(change_id: str, error: str) -> None:
    services.package_change_fail(change_id=change_id, error=error)


ACTIVITIES: list[Callable] = [package_change_execute, package_change_fail]
