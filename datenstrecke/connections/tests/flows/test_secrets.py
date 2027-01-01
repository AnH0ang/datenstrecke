"""What a connection signs in with is seen by the service that it belongs to, and by nobody else."""

from base64 import b64encode
from collections.abc import Generator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import pytest
from django.db import connection as database
from django.urls import reverse

from datenstrecke.connections.services.connections import connection_set, connection_test
from datenstrecke.connections.services.shared_connections import shared_connection_set, shared_connection_test
from datenstrecke.connections.tests.types import account, dav_server, library, sftp_server, spreadsheet
from datenstrecke.connections.tests.types.web_service import serving
from datenstrecke.connections.types import BaseConnection
from datenstrecke.integrations.runtime import process_environment
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.payload import Payload
from datenstrecke.runs.runtime import Runtime
from datenstrecke.runs.selectors.payloads import payload_get
from datenstrecke.runs.tests.utils import build

pytestmark = pytest.mark.django_db

SECRET = "hush-hush"
TOKEN = "tok-hush"


@pytest.fixture
def oauth() -> Generator[dict[str, Any]]:
    """A web service with a token of its own. It repeats what it was given when it refuses."""
    with serving() as service:

        def answer(path: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
            if path == "/v1/token":
                form = {name: values[0] for name, values in parse_qs(service.bodies[-1].decode()).items()}
                if form.get("client_secret") != SECRET:
                    return 401, {"error": "invalid_client"}, {}
                return {"access_token": TOKEN, "expires_in": 3600}
            if path == "/v1/broken":
                return 400, f"No {headers.get('authorization')} for {SECRET}", {}
            return [{"id": 1}]

        service.answer = answer
        yield {
            "type": "rest",
            "url": service.url,
            "sign_in": "oauth",
            "token_url": f"{service.url}/token",
            "client_id": "etl",
            "client_secret": SECRET,
        }


@pytest.fixture
def tunnel(tmp_path: Path) -> Generator[dict[str, Any]]:
    """The database of the test, behind an SSH server."""
    given = database.settings_dict
    place = f"{given['HOST']}:{given['PORT']}/{given['NAME']}"
    with sftp_server.serving(tmp_path) as server:
        yield {
            "type": "database",
            "url": f"postgresql://{given['USER']}@{place}",
            "password": given["PASSWORD"],
            "ssh_host": "127.0.0.1",
            "ssh_port": server.port,
            "ssh_user": "etl",
            "ssh_host_key": server.key.fingerprint,
            "ssh_password": server.password,
        }


@pytest.fixture
def webdav(tmp_path: Path) -> Generator[dict[str, Any]]:
    (tmp_path / "cloud").mkdir()
    (tmp_path / "cloud/orders.csv").write_text("id\n1\n")
    with dav_server.serving(tmp_path / "cloud") as cloud:
        cloud.password = SECRET
        yield {"type": "webdav", "url": cloud.url, "user": "etl", "password": SECRET}


@pytest.fixture
def sharepoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[dict[str, Any]]:
    (tmp_path / "library").mkdir()
    (tmp_path / "library/orders.csv").write_text("id\n1\n")
    with library.opened(tmp_path / "library", monkeypatch) as found:
        found.secret = SECRET
        app = {"tenant": "contoso.com", "client_id": "etl", "client_secret": SECRET}
        yield {"type": "sharepoint", "site": library.SITE, **app}


@pytest.fixture
def google_sheets(monkeypatch: pytest.MonkeyPatch) -> Generator[dict[str, Any]]:
    with spreadsheet.opened(monkeypatch) as found:
        found.put("Orders", ["id"], [1])
        key = spreadsheet.key_file(private_key_id=SECRET)
        yield {"type": "google_sheets", "spreadsheet": spreadsheet.ID, "service_account_key": key}


@pytest.fixture
def hubspot(monkeypatch: pytest.MonkeyPatch) -> Generator[dict[str, Any]]:
    with account.opened(monkeypatch) as found:
        found.token, found.records = SECRET, {"0-1": [{"email": "anna@example.com"}]}
        yield {"type": "hubspot", "token": SECRET}


PLACES = {
    "oauth": ("request: {path: orders}", "request: {path: broken}"),
    "tunnel": ("query: SELECT 1 AS id", "query: SELECT nothing"),
    "webdav": ("path: orders.csv", "path: broken.csv"),
    "sharepoint": ("path: orders.csv", "path: broken.csv"),
    "google_sheets": ("table: Orders", "table: Broken"),
    "hubspot": ("table: contacts", "table: broken"),
}
"""Something that is there, and something that is not."""


@pytest.mark.parametrize("lent", [False, True])
@pytest.mark.parametrize("kind", list(PLACES))
def test_no_secret_is_shown_or_written_down(server: Path, shop, owner, client_of, inline, request, kind, lent, caplog):
    """Neither the one of a project nor the one of a shared connection."""
    given = request.getfixturevalue(kind)
    secrets = BaseConnection.registry[given["type"]].secrets
    # The password of the database of the tests is a word that stands everywhere.
    hidden = {value for name, value in given.items() if name in secrets and "hush" in value}
    assert hidden
    if lent:
        both = {"prod": given, "dev": given}
        shared = shared_connection_set(
            name="central", description="", everywhere=False, projects=["shop"], bindings=both
        )
        assert shared_connection_test(connection=shared, kind="prod").error == ""
        given = {"shared": "central"}
    connection = connection_set(project=shop, name="partner", description="", bindings={"prod": given, "dev": given})
    assert connection_test(connection=connection, kind="dev").error == ""
    flow = "datasets:\n" + "".join(
        f"  {name}: {{connection: partner, stored: true, {place}}}\n"
        for name, place in zip(("good", "bad"), PLACES[kind], strict=True)
    )
    files = {"flows/partner.yaml": flow}
    repositories.commit_write(folder_of("shop"), "work", files, "Read from the partner", "Olga", "owner@example.com")
    run = build(shop, owner, inline, targets=["good", "bad"])
    assert set(run.nodes.values_list("node", "status")) == {("good", "built"), ("bad", "failed")}

    client, seen = client_of(owner), [caplog.text]
    for name, args in (
        ("connections:connection-list", ["shop"]),
        ("runs:run-get", ["shop", str(run.id)]),
        ("runs:node-get", ["shop", "good"]),
        ("runs:node-list", ["shop"]),
        ("access:audit-list", ["shop"]),
        ("access:instance-audit-list", []),
        ("connections:shared-connection-list", []),
        ("connections:lent-connection-list", ["shop"]),
    ):
        response = client.get(reverse(f"api:{name}", args=args, query={"env": "work"}))
        assert response.status_code == 200, name
        seen.append(response.content.decode())
    checked = client.post(reverse("api:flows:check-run", args=["shop"], query={"env": "work"}), {}, format="json")
    seen.append(checked.content.decode())
    payload, _ = payload_get(project=shop, environment="work", commit=run.commit)
    seen.append(str(payload))
    for path in (server / "store").rglob("*"):
        # Snapshots with their fingerprints, and the logs of the run.
        seen.append(path.read_bytes().decode(errors="replace") if path.is_file() else path.name)
    with database.cursor() as cursor:
        for table in ("binding", "sharedbinding"):
            cursor.execute(f"SELECT config, secrets, test_error FROM connections_{table}")
            seen.append(str(cursor.fetchall()))
        cursor.execute("SELECT plan, error FROM runs_run")
        seen.append(str(cursor.fetchall()))
    everything = "\n".join(seen)
    assert "partner" in everything
    pairs = {b64encode(f"{given.get('user', 'etl')}:{secret}".encode()).decode() for secret in hidden}
    assert [secret for secret in {*hidden, *pairs, SECRET, TOKEN} if secret in everything] == []
    assert "PRIVATE KEY" not in everything


def test_a_secret_reaches_no_connection_but_its_own(shop, monkeypatch):
    """The password of `crm_ssh` belongs to an administrator. Whoever names a connection `crm` and leaves the SSH
    password out does not get it, although both names end in the same words."""
    central = {"type": "database", "url": "postgresql://reader@db.internal/crm", "password": "hush"}
    shared_connection_set(
        name="central", description="", everywhere=False, projects=["shop"], bindings={"dev": central}
    )
    own = {"type": "mysql", "host": "localhost", "database": "x", "user": "x", "ssh_host": "h", "ssh_user": "u"}
    connection_set(project=shop, name="crm_ssh", description="", bindings={"dev": {"shared": "central"}})
    connection_set(
        project=shop, name="crm", description="", bindings={"dev": {**own, "ssh_host_key": "SHA256:x", "password": "a"}}
    )
    payload, secrets = payload_get(
        project=shop, environment="work", commit=MAIN, task="inspect", checkout="", result=""
    )
    for name, value in process_environment("/home", secrets).items():
        monkeypatch.setenv(name, value)
    found = Runtime(Payload.model_validate(payload)).connections
    assert (found["crm_ssh"].password, found["crm_ssh"].ssh_password) == ("hush", "")
    assert (found["crm"].password, found["crm"].ssh_password) == ("a", "")
