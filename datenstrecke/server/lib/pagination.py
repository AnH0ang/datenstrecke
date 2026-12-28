"""Lists that grow while somebody pages through them. A page starts after a row, not after a number of rows."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import urlencode

import msgspec
from litestar import Request
from litestar.params import Parameter
from sqlalchemy import Select, tuple_

from datenstrecke.server.db.session import Session
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.lib.schema import Output

Limit = Annotated[int, Parameter(ge=1, le=200, description="How many entries a page has")]
Cursor = Annotated[str, Parameter(description="Where the page starts, from `next` or `previous`")]


class Page(Output, kw_only=True):
    """A part of a list, newest entry first. A subclass says what is in its `results`."""

    next: Annotated[str | None, msgspec.Meta(description="The address of the page with older entries")] = None
    previous: Annotated[str | None, msgspec.Meta(description="The address of the page with newer entries")] = None


class Place(msgspec.Struct, array_like=True):
    """The row that a page starts after. Its id tells rows of the same moment apart."""

    created_at: datetime
    id: str
    back: bool = False


async def page_read[P: Page](
    session: Session,
    statement: Select[*tuple[Any, ...]],
    model: Any,
    page: type[P],
    *,
    request: Request,
    cursor: str,
    limit: int,
) -> P:
    """The page of a list whose rows have a time and an id, and the addresses of the pages beside it."""
    place = place_read(cursor) if cursor else None
    key, back = tuple_(model.created_at, model.id), place is not None and place.back
    if place:
        row = tuple_(place.created_at, model.id.type.python_type(place.id))
        statement = statement.where(key > row if back else key < row)
    order = (model.created_at.asc(), model.id.asc()) if back else (model.created_at.desc(), model.id.desc())
    # One row more than asked for says whether there is another page.
    rows = (await session.execute(statement.order_by(*order).limit(limit + 1))).all()
    more, rows = len(rows) > limit, rows[:limit]
    if back:
        rows = rows[::-1]

    def address(row: Any, *, back: bool) -> str:
        written = msgspec.json.encode(Place(row.created_at, str(row.id), back))
        query = {**request.query_params.dict(), "cursor": [urlsafe_b64encode(written).decode()]}
        return str(request.url.with_replacements(query=urlencode(query, doseq=True)))

    found = {
        "results": rows,
        "next": address(rows[-1], back=False) if rows and (more or back) else None,
        "previous": address(rows[0], back=True) if rows and (more if back else place) else None,
    }
    return msgspec.convert(found, page, from_attributes=True)


def place_read(cursor: str) -> Place:
    try:
        return msgspec.json.decode(urlsafe_b64decode(cursor), type=Place)
    except ValueError as error:
        raise ApplicationError("Invalid cursor", code="invalid", attr="cursor") from error
