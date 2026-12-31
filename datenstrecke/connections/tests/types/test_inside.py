"""A flow names paths below the address of a connection. The rest of the server is none of its business."""

import pytest
from pydantic import ValidationError

from datenstrecke.connections.types import Place
from datenstrecke.connections.types.inside import leaves
from datenstrecke.connections.types.local import Local
from datenstrecke.connections.types.sharepoint import SharePoint
from datenstrecke.connections.types.webdav import WebDav
from datenstrecke.core.exceptions import DefinitionError

OUTSIDE = [
    "..",
    "a/..",
    "%2e%2e/admin",
    "%2E./admin",
    "..%2fadmin",
    "..%2Fadmin",
    "x/%2E%2E/%2E%2E/admin",
    "%252e%252e%252fadmin",
    "..\\admin",
    "x\\..\\..\\admin",
    "..%5cadmin",
    "..;/admin",
    "..;a=1/admin",
    "%2e%2e%3b/admin",
    "x\0/admin",
    "x%00",
    f"%{'25' * 20}2e",
]


@pytest.mark.parametrize("path", OUTSIDE)
def test_a_path_cannot_leave_in_any_spelling(path, tmp_path):
    assert leaves(path)
    (tmp_path / "in").mkdir()
    for connection in (WebDav(url="http://127.0.0.1:9", user="etl"), Local(root=str(tmp_path / "in"))):
        with pytest.raises(DefinitionError, match="must stay inside the connection"):
            connection.scan(Place(path=path, format="csv"))
        with pytest.raises(DefinitionError, match="must stay inside the connection"):
            connection.browse(path)


@pytest.mark.parametrize("path", OUTSIDE)
def test_neither_can_the_folder_of_a_connection(path):
    with pytest.raises(ValidationError, match="must stay inside the address"):
        WebDav(url="https://cloud.example.com/dav", root=path)
    with pytest.raises(ValidationError, match="must stay inside the library"):
        SharePoint(site="https://contoso.sharepoint.com", tenant="contoso.com", client_id="etl", root=path)


@pytest.mark.parametrize(
    "path",
    ["", "a/b.csv", "a..b", "...", "v1..2/x", "50% ?.csv", "a;b=1/c", "a%2fb", "Gr%C3%B6%C3%9Fe", "a\\b", ".x/y"],
)
def test_other_names_are_fine(path):
    assert not leaves(path)
