"""Answers without rows, which are no error as long as somebody knows the columns."""

from collections.abc import Generator
from typing import Any

import pytest

from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import Place
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.rest import Rest
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.projects.tests.folders import Folder

ORDERS = [{"id": 1, "amount": 2.5, "note": None}]
FLOW = """
datasets:
  orders:
    connection: api
    request: {path: orders, rows: ROWS}
transforms:
  total:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - filter: amount > 1
"""


@pytest.fixture
def service() -> Generator[Service]:
    with serving() as found:
        yield found


@pytest.fixture
def shop(service: Service, folder: Folder) -> Folder:
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}'}}\n")
    folder.write("flows/main.yaml", FLOW.replace("ROWS", '""'))
    return folder


def columns(shop: Folder, dataset: str = "orders") -> dict[str, str]:
    local = shop.local()
    manifest = local.store().manifest_get(dataset, local.current()[dataset])
    assert manifest
    assert manifest.output
    return {column.name: column.type for column in manifest.output.columns}


def test_a_day_without_orders_keeps_the_columns(service, shop: Folder):
    service.answer = lambda path, params, headers: ORDERS
    shop.build()
    before = columns(shop)
    service.answer = lambda path, params, headers: []
    # Another request, so that the check has to ask as well.
    shop.replace("flows/main.yaml", "path: orders", "path: orders_of_today")
    assert shop.check().diagnostics == []
    for _ in range(2):
        assert shop.build() == {"orders": "built", "total": "built"}
        assert (columns(shop), columns(shop, "totals")) == (before, before)
        assert shop.frame("totals").collect().height == 0
    service.answer = lambda path, params, headers: ORDERS
    shop.build()
    assert shop.frame("totals").collect().height == 1


def test_the_contract_names_the_columns_of_the_first_day(service, shop: Folder):
    service.answer = lambda path, params, headers: []
    [problem] = shop.check().diagnostics
    assert "Name them in a schema check of the dataset" in problem.message
    assert problem.node == "orders"
    contract = 'rows: ""}\n    checks:\n      - schema: {id: Int64, amount: Float64}'
    shop.replace("flows/main.yaml", 'rows: ""}', contract)
    assert shop.check().diagnostics == []
    assert shop.build() == {"orders": "built", "total": "built"}
    assert columns(shop, "totals") == {"id": "Int64", "amount": "Float64"}
    # The contract needs to name only what counts. The others are known from the build before.
    service.answer = lambda path, params, headers: ORDERS
    shop.build()
    shop.replace("flows/main.yaml", "{id: Int64, amount: Float64}", "{amount: Float64}")
    service.answer = lambda path, params, headers: []
    shop.build()
    assert list(columns(shop, "totals")) == ["id", "amount", "note"]


NOTHING: list[tuple[str, Any]] = [
    ("", []),
    ("", {}),
    ("", (204, "", {})),
    ("data.items", {"data": {"items": []}}),
    ("data.items", {"data": {"items": None}, "errors": []}),
    ("", (200, "id,amount,note\n", {"Content-Type": "text/csv"})),
    ("", (200, "", {"Content-Type": "application/x-ndjson"})),
]


@pytest.mark.parametrize(("rows", "answer"), NOTHING)
def test_every_way_to_say_that_there_is_nothing(service, shop: Folder, rows, answer):
    path = f"rows: {rows}" if rows else 'rows: ""'
    shop.replace("flows/main.yaml", 'rows: ""', path)
    shop.replace(
        "flows/main.yaml", "    request", "    checks:\n      - schema: {id: Int64, amount: Float64}\n    request"
    )
    service.answer = lambda path, params, headers: answer
    assert shop.build()["total"] == "built"
    found = columns(shop)
    assert (found["id"], found["amount"], found.get("note", "String")) == ("Int64", "Float64", "String")


@pytest.mark.parametrize(
    ("rows", "answer"),
    [
        ("data.orders", {"data": {"orders": None}, "errors": [{"message": "Too many"}]}),
        ("data.orders", {"data": {"orders": []}, "errors": [{"message": "Too many"}]}),
        ("items", {"error": "Too many"}),
        ("", (500, "Too many", {})),
        ("", (404, "Too many", {})),
        ("", "<html>Too many</html>"),
    ],
)
def test_an_error_is_no_empty_answer(service, rows, answer):
    service.answer = lambda path, params, headers: answer
    asked = Place(connection="api", request=Request(path="orders", rows=rows))
    with pytest.raises((DefinitionError, ConnectionError), match="Too many"):
        Rest(url=service.url).head(asked, 1)


def test_an_error_does_not_end_the_pages(service):
    """Before, a service that was busy on the third page seemed to have only two."""
    pages = {"1": {"items": ORDERS}, "2": {"items": [{"id": 2}]}, "3": {"error": "Too many"}}
    service.answer = lambda path, params, headers: pages[params["page"]]
    request = Request.model_validate({"rows": "items", "pages": {"type": "number"}})
    with pytest.raises(DefinitionError, match="Too many"):
        Rest(url=service.url).scan(Place(connection="api", request=request))
    pages["3"] = {"items": [], "error": "There are no more pages"}
    assert Rest(url=service.url).scan(Place(connection="api", request=request)).collect().height == 2


def test_without_columns_it_stays_an_error(service):
    service.answer = lambda path, params, headers: []
    with pytest.raises(StepError, match="nobody can tell its columns"):
        Rest(url=service.url).scan(Place(connection="api", request=Request()))
