"""What a trigger sees when it looks at data."""

from collections.abc import Iterator

from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.connections.types import BaseConnection, Place
from datenstrecke.connections.types.service import BaseServiceConnection
from datenstrecke.core.diagnostic import Diagnostic
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.hashing import digest
from datenstrecke.core.messages import message_of
from datenstrecke.flows.dataset import Dataset
from datenstrecke.runs.workspace import Workspace

ROWS = 1_000


class Look(BaseModel):
    state: str
    """Changes with the data. Empty while a file or a table is missing: there is nothing to build from yet."""
    settled: bool
    """Whether the state is complete. Files can still be written, and have to look the same twice."""


def watch_look(workspace: Workspace, trigger: str) -> Look:
    manifest = workspace.project.manifest
    watch = manifest.triggers[trigger].watch if manifest and trigger in manifest.triggers else None
    if watch is None:
        raise DefinitionError(f"The trigger {trigger} watches no data")
    if watch.query:
        query = Dataset(connection=watch.connection, query=watch.query)
        return Look(state=query_state(workspace, query), settled=True)
    datasets = [workspace.project.datasets[name] for name in watch.datasets]
    states = [dataset_state(workspace, name) for name in watch.datasets]
    return Look(
        state=digest(repr(states)) if all(states) else "",
        settled=all(dataset.connected(workspace.context).settled(dataset) for dataset in datasets),
    )


def dataset_state(workspace: Workspace, name: str) -> str:
    dataset = workspace.project.datasets[name]
    connection, place = dataset.connected(workspace.context), dataset.filled(workspace.context)
    if not connection.tells(place):
        raise DefinitionError(silent(name, place, connection))
    try:
        if not connection.exists(place):
            return ""
        if state := connection.state(place):
            return f"{connection.identity()}|{state}"
    except DefinitionError as error:
        if error.code == "missing_source":
            return ""
        raise
    raise DefinitionError(f"The server did not answer, or does not say when {name} has changed")


def query_state(workspace: Workspace, query: Dataset) -> str:
    rows = query.scan(workspace.context).head(ROWS + 1).collect().rows()
    if len(rows) > ROWS:
        raise DefinitionError(f"The query gives more than {ROWS:,} rows. Ask for a summary, such as MAX(updated_at)")
    # Without an ORDER BY, a database may give the same rows in another order.
    return digest(repr(sorted(map(repr, rows))))


def silent(name: str, place: Place, connection: BaseConnection) -> str:
    if place.request:
        text = f"A web service does not tell when {name} has changed, unless it is one file with `refresh: always`"
        return f"{text}. Start the trigger on a schedule instead"
    if isinstance(connection, BaseServiceConnection):
        return f"Nothing tells when {name} has changed. Start the trigger on a schedule instead"
    return f"A database does not tell when {name} has changed. Watch a query instead"


def watches_check(workspace: Workspace) -> Iterator[Diagnostic]:
    """Whether the connections can tell what the triggers want to know, and whether the queries run."""
    project, context = workspace.project, workspace.context
    for key, trigger in (project.manifest.triggers if project.manifest else {}).items():
        watch = trigger.watch
        for index, name in enumerate(watch.datasets if watch else []):
            place = project.datasets.get(name)
            connection = context.connections.get(place.connection or "") if place else None
            if place and isinstance(connection, BaseConnection) and not connection.tells(place):
                text = silent(name, place, connection)
                yield project.diagnostic_manifest(("triggers", key, "watch", "datasets", index), text)
        # Triggers run only in prod, so a branch does not need the connection.
        if watch and watch.query and (watch.connection in context.connections or context.environment == "prod"):
            try:
                Dataset(connection=watch.connection, query=watch.query).scan(context).collect_schema()
            except (PolarsError, DefinitionError, ImportError, OSError) as error:
                at = "connection" if isinstance(error, DefinitionError) and error.field == "connection" else "query"
                yield project.diagnostic_manifest(("triggers", key, "watch", at), message_of(error))
