from collections.abc import Callable

from temporalio import activity

from datenstrecke.reports.services import sending


@activity.defn
def report_send(alert_id: str) -> None:
    sending.report_send(alert_id=alert_id)


ACTIVITIES: list[Callable] = [report_send]
