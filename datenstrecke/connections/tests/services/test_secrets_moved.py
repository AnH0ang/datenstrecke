"""Whoever may change a connection never sees its secrets, and cannot have them sent to a server of their own."""

from typing import Any

import pytest

from datenstrecke.connections.services.connections import connection_set
from datenstrecke.connections.services.shared_connections import shared_connection_set
from datenstrecke.connections.types import BaseConnection
from datenstrecke.core.exceptions import ApplicationError

SSH = {"ssh_host": "bastion", "ssh_user": "etl", "ssh_host_key": "SHA256:a", "ssh_password": "hush"}
DATABASE = {"type": "database", "url": "postgresql://etl@db/crm", "password": "hush", **SSH}
MYSQL = {"type": "mysql", "host": "db", "database": "crm", "user": "etl", "password": "hush", **SSH}
SFTP = {"type": "sftp", "host": "files", "user": "etl", "host_key": "SHA256:a", "private_key": "hush"}
WEBDAV = {"type": "webdav", "url": "https://cloud.example.com/dav", "user": "etl", "password": "hush"}
S3 = {"type": "s3", "bucket": "lake", "region": "eu-central-1", "access_key_id": "AK", "secret_access_key": "hush"}
REST = {"type": "rest", "url": "https://api.example.com/v1", "sign_in": "bearer", "token": "hush"}
OAUTH = {
    "type": "rest",
    "url": "https://api.example.com/v1",
    "sign_in": "oauth",
    "token_url": "https://api.example.com/token",
    "client_id": "etl",
    "client_secret": "hush",
}
SNOWFLAKE = {"type": "snowflake", "account": "acme-one", "database": "SHOP", "user": "etl", "password": "hush"}
ICEBERG = {"type": "iceberg", "uri": "https://catalog.example.com", "credential": "id:hush"}
SHAREPOINT = {
    "type": "sharepoint",
    "site": "https://contoso.sharepoint.com/sites/Finance",
    "tenant": "contoso.com",
    "client_id": "etl",
    "client_secret": "hush",
}
SHEETS = {
    "type": "google_sheets",
    "spreadsheet": "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms",
    "service_account_key": "hush",
}
DATABRICKS = {
    "type": "databricks",
    "host": "dbc.example.com",
    "http_path": "/sql/1",
    "catalog": "main",
    "token": "hush",
}


def change(project: Any, lent: bool, values: dict[str, Any]) -> dict[str, str]:
    """Set the connection of a project or the one of an administrator, and what it has for secrets then."""
    if lent:
        connection = shared_connection_set(
            name="crm", description="", everywhere=False, projects=[], bindings={"prod": values}
        )
    else:
        connection = connection_set(project=project, name="crm", description="", bindings={"prod": values})
    binding = connection.bindings.get(kind="prod")
    return {**binding.secrets, **{name: binding.config.get(name) for name in values if name not in binding.secrets}}


def without_secrets(given: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in given.items() if "hush" not in str(value)}


@pytest.mark.parametrize("lent", [False, True])
@pytest.mark.parametrize(
    ("given", "changed"),
    [
        (OAUTH, {"token_url": "https://evil.example.com/token"}),
        (OAUTH, {"url": "https://evil.example.com"}),
        (REST, {"url": "http://api.example.com/v1"}),
        # A server that hosts several names sends the whole request to this one.
        (REST, {"headers": {"Host": "evil.example.com"}}),
        (WEBDAV, {"url": "https://evil.example.com/dav"}),
        (DATABASE, {"url": "postgresql://etl@evil/crm"}),
        (DATABASE, {"ssh_host": "evil"}),
        (MYSQL, {"host": "evil"}),
        (MYSQL, {"port": 13306}),
        (MYSQL, {"ssh_host": "evil"}),
        (MYSQL, {"ssh_port": 2222}),
        (MYSQL, {"ssh_host_key": "SHA256:b"}),
        (MYSQL, {"ssh_host": ""}),
        ({**MYSQL, "encryption": "verified"}, {"encryption": "preferred"}),
        (SFTP, {"host": "evil"}),
        (SFTP, {"port": 2222}),
        (SFTP, {"host_key": "SHA256:b"}),
        (S3, {"endpoint_url": "https://evil.example.com"}),
        (SNOWFLAKE, {"account": "evil"}),
        (ICEBERG, {"token_url": "https://evil.example.com"}),
        (DATABRICKS, {"host": "evil"}),
        # Whoever owns another directory sees who tries to sign in there.
        (SHAREPOINT, {"tenant": "evil.example.com"}),
    ],
)
def test_a_secret_goes_to_no_other_place_than_it_was_given_for(shop, lent, given, changed):
    before = change(shop, lent, dict(given))
    hidden = [name for name, value in given.items() if "hush" in str(value)]
    with pytest.raises(ApplicationError, match="its secrets have to be given again") as refused:
        change(shop, lent, {**without_secrets(given), **changed})
    assert refused.value.code == "secrets_needed"
    assert all(name.replace("_", " ") in refused.value.message for name in hidden)
    # One of them is not enough, and nothing has changed.
    if len(hidden) > 1:
        with pytest.raises(ApplicationError, match=f"given again: {hidden[1].replace('_', ' ')}$"):
            change(shop, lent, {**without_secrets(given), **changed, hidden[0]: "new"})
    assert change(shop, lent, without_secrets(given)) == before
    after = change(shop, lent, {**given, **changed, **dict.fromkeys(hidden, "id:new")})
    assert [after[name] for name in hidden] == ["id:new"] * len(hidden)


@pytest.mark.parametrize(
    ("given", "changed"),
    [
        (OAUTH, {"scope": "read", "timeout": 5, "allow_post": True}),
        (WEBDAV, {"root": "exports"}),
        (MYSQL, {"database": "other", "port": "3306"}),
        (S3, {"bucket": "lake/raw"}),
        (SFTP, {"root": "/exports"}),
        (SNOWFLAKE, {"warehouse": "BIG", "role": "ETL"}),
        # Google and Microsoft get them, whatever is read there.
        (
            SHEETS,
            {"spreadsheet": "https://docs.google.com/spreadsheets/d/2BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit"},
        ),
        (SHAREPOINT, {"site": "https://contoso.sharepoint.com/sites/Sales", "library": "Reports", "root": "2026"}),
    ],
)
def test_what_leads_to_the_same_place_keeps_them(shop, given, changed):
    change(shop, False, dict(given))
    after = change(shop, False, {**without_secrets(given), **changed})
    assert {name: after[name] for name in given if "hush" in str(given[name])} == {
        name: value for name, value in given.items() if "hush" in str(value)
    }


def test_an_empty_one_says_that_there_is_none_any_more(shop):
    """The token of the old sign-in is not needed at the new address."""
    change(shop, False, dict(REST))
    after = change(shop, False, {**OAUTH, "url": "https://new.example.com", "token": ""})
    assert (after["client_secret"], after["token"]) == ("hush", None)


def test_a_type_that_says_nothing_about_it_is_asked_every_time(shop, monkeypatch):
    """A package can add one, and has maybe never thought of it."""
    monkeypatch.setattr(BaseConnection.registry["sftp"], "tuning", ())
    change(shop, False, dict(SFTP))
    with pytest.raises(ApplicationError, match="given again"):
        change(shop, False, {**without_secrets(SFTP), "root": "/exports"})
