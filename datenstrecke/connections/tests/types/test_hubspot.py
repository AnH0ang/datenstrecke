"""The records of a HubSpot account, against a stand-in for it inside the test."""

import logging
import time as clock
from collections.abc import Generator
from datetime import UTC, date, datetime
from types import SimpleNamespace

import polars as pl
import pytest

from datenstrecke.connections.tests.types.account import Account, opened
from datenstrecke.connections.types import Place, hubspot, web
from datenstrecke.connections.types.hubspot import HubSpot
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.flows.schemas import schema_of
from datenstrecke.projects.tests.folders import MANIFEST, Folder

ANNA = {
    "email": "anna@example.com",
    "amount": "1500.50",
    "newsletter": "true",
    "birthday": "1990-02-28",
    "createdate": "2026-12-31T03:30:17.123Z",
    "stage": "lead;customer",
}
BEN = {"email": "", "amount": "much", "newsletter": "false", "createdate": "2026-12-31T03:30:17Z"}


@pytest.fixture
def account(monkeypatch: pytest.MonkeyPatch) -> Generator[Account]:
    with opened(monkeypatch) as found:
        found.records = {"0-1": [ANNA, BEN], "0-3": [], "p1234_cars": [{"email": "a car"}]}
        yield found


def connection(token: str = "pat-eu1-hush") -> HubSpot:
    return HubSpot(token=token)


def rows(name: str = "contacts") -> pl.DataFrame:
    return connection().scan(Place(table=name)).collect()


def test_records_have_the_types_of_their_properties(account):
    found = rows()
    assert found.schema == {
        "id": pl.String,
        "email": pl.String,
        "amount": pl.Float64,
        "newsletter": pl.Boolean,
        "birthday": pl.Date,
        "createdate": pl.Datetime("us", "UTC"),
        "stage": pl.String,
    }
    assert found.rows() == [
        (
            "1",
            "anna@example.com",
            1500.5,
            True,
            date(1990, 2, 28),
            datetime(2026, 12, 31, 3, 30, 17, 123_000, UTC),
            "lead;customer",
        ),
        # What somebody has emptied, and what does not fit its type, is empty.
        ("2", None, None, False, None, datetime(2026, 12, 31, 3, 30, 17, tzinfo=UTC), None),
    ]
    # Without records, the columns are the same.
    assert rows("deals").schema == found.schema
    assert rows("p1234_cars")["email"].to_list() == ["a car"]


def test_all_pages_are_read(account):
    account.records["0-1"] = [{"email": f"{index}@example.com"} for index in range(1, 251)]
    found = rows()
    assert found["email"].to_list() == [f"{key}@example.com" for key in found["id"]]
    assert found["id"].n_unique() == 250
    assert [params.get("after") for params in account.service.params()[1:]] == [None, "101", "201"]


def test_the_first_rows_need_only_the_first_page(account):
    account.records["0-1"] = [ANNA] * 250
    assert connection().head(Place(table="contacts"), 5).collect().height == 5
    assert connection().head(Place(table="contacts"), 1000).collect().height == 100
    # The properties and one page, each time.
    assert [params.get("limit") for params in account.service.params()] == [None, "5", None, "100"]


def test_many_properties_do_not_make_an_address_too_long(account, monkeypatch):
    monkeypatch.setattr(hubspot, "ADDRESS", 200)
    account.kinds = {f"property_{index}": "number" for index in range(50)}
    account.records["0-1"] = [dict.fromkeys(account.kinds, f"{key}.5") for key in range(150)]
    found = rows()
    assert found.columns == ["id", *account.kinds]
    assert found.null_count().transpose().to_series().sum() == 0
    # The answer to the other names comes in another order, so the ID says what belongs together.
    assert found.select(pl.all_horizontal(pl.exclude("id") == pl.col("id").cast(pl.Float64) - 0.5)).to_series().all()
    assert (account.asked("GET"), account.asked("POST")) == (3, 2)
    assert max(len(params.get("properties", "")) for params in account.service.params()) <= 200
    # A record that is deleted while it is read is left out, and not half empty.
    account.deleted = {"7"}
    assert rows().height == 149


def test_a_property_that_is_called_id_leaves_the_id_alone(account):
    account.kinds = {"id": "number", "email": "string"}
    assert rows().columns == ["id", "email"]
    assert rows()["id"].to_list() == ["1", "2"]


def test_the_objects_are_listed(account):
    standard = ["contacts", "companies", "deals", "tickets", "products", "line_items"]
    # An account without objects of its own is as good as any other.
    assert [entry.path for entry in connection().browse()] == standard
    account.custom = ["cars"]
    found = connection().browse()
    assert [entry.path for entry in found] == [*standard, "p1234_cars"]
    assert (found[-1].name, found[-1].kind) == ("cars", "table")
    assert [entry.path for entry in connection().browse("p1234")] == ["p1234_cars"]


def test_a_busy_hubspot_is_asked_again(account, monkeypatch):
    waits: list[float] = []

    def wait(seconds: float) -> None:
        waits.append(seconds)
        account.refusal = None if len(waits) == 2 else account.refusal

    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=wait, monotonic=clock.monotonic))
    account.refusal = account.error(429, "You have reached your ten_secondly_rolling limit.", "RATE_LIMITS")
    # Somebody is waiting for the first rows, so they come at once or not at all.
    with pytest.raises(ConnectionError, match=r"answered 429 .*ten_secondly_rolling limit$"):
        connection().head(Place(table="contacts"), 1)
    assert (rows().height, waits) == (2, [2, 4])


@pytest.mark.parametrize(
    ("name", "refusal", "field", "message"),
    [
        ("contacts", (403, "Missing scopes", ""), "connection", "The token needs the scope crm.objects.contacts.read"),
        ("p1_cars", (403, "Missing scopes", ""), "connection", "The token needs the scope crm.objects.custom.read"),
        ("contacs", None, "table", r"HubSpot has no object contacs\. Did you mean contacts\?"),
        ("cars", None, "table", r"no object cars\. It has contacts, companies, .*, line_items, p1234_cars$"),
    ],
)
def test_a_refusal_says_what_to_do(account, name, refusal, field, message):
    account.custom = ["cars"]
    account.refusal = refusal and account.error(*refusal)
    with pytest.raises(DefinitionError, match=message) as failed:
        rows(name)
    assert failed.value.field == field


def test_it_is_only_read(account):
    with pytest.raises(DefinitionError, match="A hubspot connection can only be read"):
        connection().sink(pl.LazyFrame({"id": [1]}), Place(table="contacts"))
    with pytest.raises(DefinitionError, match="takes a table, which is an object such as contacts") as refused:
        connection().scan(Place(query="SELECT 1"))
    assert refused.value.field == "query"
    assert account.service.asked == []


def test_the_token_is_in_no_error_and_no_log(account, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(DefinitionError, match=r"credentials not found: Bearer •••\. Check the token") as wrong:
        connection("pat-eu1-hushhush").browse()
    found = connection()
    found.browse()
    assert "hush" not in f"{wrong.value} {caplog.text} {found.identity()}"
    # Another account has other records, also when nothing else tells them apart.
    assert found.identity() != connection("pat-eu1-other").identity()
    assert found.identity() == connection(" pat-eu1-hush\n").identity()
    shape = schema_of("connection")["$defs"]["HubSpot"]["properties"]
    assert shape["token"]["writeOnly"]


def test_a_flow_reads_from_there(account, folder: Folder):
    folder.write("connections.yaml", "crm: {type: hubspot, token: pat-eu1-hush}\n")
    folder.write(
        "flows/main.yaml",
        "datasets:\n  people: {connection: crm, table: contacts, refresh: 1d}\n  known: {}\n"
        "transforms:\n  pick:\n    type: query\n    inputs: {data: people}\n    outputs: {data: known}\n"
        "    ops:\n      - filter: email IS NOT NULL\n",
    )
    folder.write(
        "datenstrecke.yaml",
        f"{MANIFEST}triggers:\n  new: {{watch: {{datasets: [people]}}, build: [known]}}\n",
    )
    message = "Nothing tells when people has changed. Start the trigger on a schedule instead"
    assert [item.message for item in folder.check().diagnostics] == [message]
    assert folder.build() == {"people": "built", "pick": "built"}
    assert folder.frame("known").collect()["email"].to_list() == ["anna@example.com"]
    # After a build, a check looks at the snapshot. HubSpot counts how often it is asked.
    before = len(account.service.asked)
    folder.check()
    assert len(account.service.asked) == before
    assert not folder.plan().work
