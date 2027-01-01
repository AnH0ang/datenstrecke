"""Questions about the rows of an environment that belong to no flow. The runtime answers them, as it does previews."""

import uuid
from collections.abc import Iterator
from typing import Any

from pydantic import ValidationError

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.explorations.types.request_trial import RequestTrial
from datenstrecke.flows.services.tasks import rows_run, task_run
from datenstrecke.integrations.store import preview_path, store_open
from datenstrecke.projects.models import Project
from datenstrecke.runs.selectors.exports import rows_export
from datenstrecke.runs.selectors.snapshots import snapshot_get


def exploration_run(
    *, project: Project, environment: str, type: str, node: str = "", snapshot: str = "", **values: Any
) -> dict[str, Any]:
    """Numbers about a dataset or a query."""
    if snapshot:
        snapshot_get(project=project, environment=environment, node=node, fingerprint=snapshot)
    asked = {"type": type, "node": node, "snapshot": snapshot, **values}
    return task_run(project=project, environment=environment, task="explore", exploration=asked)


def exploration_rows(
    *, project: Project, environment: str, node: str = "", snapshot: str = "", **values: Any
) -> tuple[dict[str, Any], bytes]:
    """One page of rows as an Arrow stream, with what is known about them."""
    if snapshot:
        snapshot_get(project=project, environment=environment, node=node, fingerprint=snapshot)
    asked = {"type": "rows", "node": node, "snapshot": snapshot, **values}
    return rows_run(project=project, environment=environment, task="explore", exploration=asked)


def comparison_run(
    *, project: Project, environment: str, against: str, node: str, before: str, after: str, **values: Any
) -> dict[str, Any]:
    """What is different between a snapshot of the environment `against` and one of `environment`."""
    snapshot_get(project=project, environment=against, node=node, fingerprint=before)
    snapshot_get(project=project, environment=environment, node=node, fingerprint=after)
    asked = {"type": "comparison", "node": node, "before": before, "after": after, **values}
    return task_run(project=project, environment=environment, task="explore", exploration=asked)


def differences_run(
    *, project: Project, environment: str, against: str, node: str, before: str, after: str, **values: Any
) -> tuple[dict[str, Any], bytes]:
    """One page of the rows that are different, as an Arrow stream."""
    snapshot_get(project=project, environment=against, node=node, fingerprint=before)
    snapshot_get(project=project, environment=environment, node=node, fingerprint=after)
    asked = {"type": "differences", "node": node, "before": before, "after": after, **values}
    return rows_run(project=project, environment=environment, task="explore", exploration=asked)


def request_try(*, project: Project, environment: str, connection: str, **values: Any) -> dict[str, Any]:
    """Send one request to a web service, and say what came back."""
    try:
        RequestTrial.model_validate({"connection": connection, **values})
    except ValidationError as error:
        first = error.errors()[0]
        field = ".".join(map(str, first["loc"]))
        raise ApplicationError(f"{field}: {first['msg'].removeprefix('Value error, ')}", code="invalid") from error
    return exploration_run(project=project, environment=environment, type="request", connection=connection, **values)


def query_export(
    *, project: Project, environment: str, query: str, ending: str, decimal_comma: bool = False
) -> tuple[dict[str, Any], Iterator[bytes]]:
    """All rows of a query as a file in pieces, with what is known about them."""
    store = store_open(project.folder)
    path = preview_path(store, uuid.uuid4().hex)
    try:
        exploration = {"type": "export", "query": query}
        answer = task_run(project=project, environment=environment, task="explore", frame=path, exploration=exploration)
        chunks = rows_export(store=store, path=path, name="result", ending=ending, decimal_comma=decimal_comma)
    except Exception:
        store.delete(path)
        raise

    def content() -> Iterator[bytes]:
        try:
            yield from chunks
        finally:
            store.delete(path)

    return answer, content()
