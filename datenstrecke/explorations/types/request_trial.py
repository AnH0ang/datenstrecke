import json
from contextlib import suppress
from typing import Any, Literal

from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.connections.types import Place
from datenstrecke.connections.types.formats import FormatName
from datenstrecke.connections.types.pages import Page
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.rest import Rest
from datenstrecke.connections.types.tree import branches_find
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.messages import message_of
from datenstrecke.explorations.types.base import BaseExploration, Found
from datenstrecke.runs.workspace import Workspace

SHOWN = 20_000
"""How many characters of an answer are shown."""


class RowList(BaseModel):
    path: str
    rows: int


class Column(BaseModel):
    name: str
    type: str


class TrialAnswer(BaseModel):
    """What came back, and what the definition makes of it. No secret is in it."""

    address: str
    status: int
    reason: str
    seconds: float
    size: int
    text: str
    """The answer. JSON is indented, and its lists are shortened."""
    lists: list[RowList] = []
    """The lists in a JSON answer, where rows can be."""
    rows: int | None = None
    columns: list[Column] = []
    next: str = ""
    """How the next page would be asked for. Empty when there is none."""
    error: str = ""
    """Why the answer cannot be read like this."""


class RequestTrial(BaseExploration):
    """One question to a web service, to see its answer and to find the rows in it."""

    type: Literal["request"] = "request"
    connection: str
    request: Request
    format: FormatName | None = None
    options: dict[str, Any] = {}

    def datasets(self, workspace: Workspace) -> list[str]:
        return []

    def explore(self, workspace: Workspace) -> Found:
        context = workspace.context
        connection = context.connections.get(self.connection)
        if connection is None:
            message = f"Connection {self.connection} has no binding in {context.environment}"
            raise DefinitionError(message, field="connection", code="no_binding")
        if not isinstance(connection, Rest):
            raise DefinitionError(f"{self.connection} is a {connection.type} connection and takes no request")
        place = Place(request=self.request, format=self.format, options=self.options).filled(context)
        return Found(self.ask(connection, place))

    def ask(self, connection: Rest, place: Place) -> TrialAnswer:
        request = connection.request(place)
        asked = request.pages.first() if request.pages else {}
        with (web := connection.web(1)).client:
            answer = web.ask(connection.question(request, asked))
        found = TrialAnswer(
            address=connection.hidden(str(answer.url)),
            status=answer.status,
            reason=answer.reason,
            seconds=answer.seconds,
            size=len(answer.content),
            text=connection.hidden(answer.content[: 2 * SHOWN].decode(errors="replace"))[:SHOWN],
        )
        with suppress(ValueError):
            body = json.loads(answer.content)
            found.text = connection.hidden(json.dumps(shortened(body), indent=2, ensure_ascii=False))[:SHOWN]
            found.lists = [RowList(path=branch.path, rows=branch.rows) for branch in branches_find(body)]
        try:
            connection.accept(answer, request)
            body, frame = connection.read(answer, place, request)
            found.rows = frame.height
            found.columns = [Column(name=name, type=str(dtype)) for name, dtype in frame.schema.items()]
            step = request.pages.next(Page(asked, body, frame.height, answer.next)) if request.pages else None
            words = ", ".join(f"{name}={value}" for name, value in step.items()) if isinstance(step, dict) else step
            found.next = connection.hidden(words or "")
        except (DefinitionError, StepError, PolarsError, OSError) as error:
            found.error = connection.hidden(message_of(error))
        return found


def shortened(tree: Any, most: int = 2) -> Any:
    """The JSON with the start of each list, so that what comes after a long one can be seen."""
    if isinstance(tree, dict):
        return {name: shortened(part) for name, part in tree.items()}
    if isinstance(tree, list):
        rest = [f"… and {len(tree) - most} more"] if len(tree) > most else []
        return [shortened(part) for part in tree[:most]] + rest
    return tree
