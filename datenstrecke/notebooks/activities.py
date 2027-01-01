from collections.abc import Callable

from temporalio import activity

from datenstrecke.notebooks.services import serving, sessions
from datenstrecke.runs.activities import beat


@activity.defn
def notebook_serve(session_id: str) -> str:
    return serving.notebook_serve(session_id=session_id, beat=beat)


@activity.defn
def notebook_session_fail(session_id: str, error: str) -> None:
    sessions.notebook_session_fail(session_id=session_id, error=error)


ACTIVITIES: list[Callable] = [notebook_serve, notebook_session_fail]
