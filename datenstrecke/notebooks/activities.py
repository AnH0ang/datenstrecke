from collections.abc import Callable
from typing import Any

from temporalio import activity

from datenstrecke.notebooks import services
from datenstrecke.runs.activities import beat


@activity.defn
def notebook_serve(session_id: str) -> str:
    return services.notebook_serve(session_id=session_id, beat=beat)


ACTIVITIES: list[Callable[..., Any]] = [notebook_serve]
