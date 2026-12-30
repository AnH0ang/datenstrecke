from temporalio import activity

from datenstrecke.releases import services


@activity.defn
def release_check() -> None:
    services.release_check()


ACTIVITIES = [release_check]
