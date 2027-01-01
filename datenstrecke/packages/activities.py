from collections.abc import Callable

from temporalio import activity

from datenstrecke.packages.services import changes, execution
from datenstrecke.runs.activities import beat


@activity.defn
def package_change_execute(change_id: str) -> str:
    return execution.package_change_execute(change_id=change_id, beat=beat)


@activity.defn
def package_change_fail(change_id: str, error: str) -> None:
    changes.package_change_fail(change_id=change_id, error=error)


ACTIVITIES: list[Callable] = [package_change_execute, package_change_fail]
