"""Everybody who sees a connection sees its address, so a password in it is no secret."""

from typing import Any

import pytest
from django.db import connection as database
from django.urls import reverse
from sqlalchemy import make_url

from datenstrecke.connections.models import Binding, SharedBinding
from datenstrecke.connections.selectors import connection_resolve
from datenstrecke.connections.services.connections import connection_set, connections_copy
from datenstrecke.connections.services.shared_connections import shared_connection_set
from datenstrecke.connections.types import BaseConnection
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.services.projects import project_create

OPEN = {
    "postgresql://etl:hu%2Fsh@db:5433/crm?sslmode=require": "postgresql://etl@db:5433/crm?sslmode=require",
    "mysql+pymysql://etl:hu/sh@db/crm": "mysql+pymysql://etl@db/crm",
    "postgresql://db/crm?user=etl&password=hu%2Fsh": "postgresql://db/crm?user=etl",
    "postgresql://db/crm?password=hu%2Fsh&user=etl": "postgresql://db/crm?user=etl",
}


def crm(url: str, **values: Any) -> dict[str, Any]:
    return {"type": "database", "url": url, **values}


@pytest.mark.parametrize("url", OPEN)
def test_it_is_refused(shop, url):
    with pytest.raises(ApplicationError, match="The password belongs into the field for it") as refused:
        connection_set(project=shop, name="crm", description="", bindings={"prod": crm(url)})
    assert "hu" not in refused.value.message
    with pytest.raises(ApplicationError, match="The password belongs into the field for it"):
        shared_connection_set(name="crm", description="", everywhere=True, projects=[], bindings={"prod": crm(url)})
    assert not Binding.objects.filter(type="database").exists()


@pytest.mark.parametrize(
    "url", ["postgresql://etl@db/crm", "postgresql://db:5432/crm", "sqlite:////data/a:b.db", "postgresql://etl:@db/crm"]
)
def test_other_addresses_are_fine(shop, url):
    connection_set(project=shop, name="crm", description="", bindings={"prod": crm(url, password="hush")})


@pytest.fixture(params=OPEN)
def before(request, shop):
    """Connections from before it was refused, one of the project and one for several."""
    connection_set(project=shop, name="crm", description="", bindings={"prod": crm("postgresql://x/y")})
    given = {"prod": crm("postgresql://x/y")}
    shared_connection_set(name="central", description="", everywhere=True, projects=[], bindings=given)
    connection_set(project=shop, name="lent", description="", bindings={"prod": {"shared": "central"}})
    for model in (Binding, SharedBinding):
        model.objects.filter(type="database").update(config={"url": request.param})
    return request.param


def test_one_from_before_works_and_is_shown_without_it(shop, owner, client_of, before):
    config, secrets = connection_resolve(project=shop, environment="prod")
    for name in ("crm", "lent"):
        # The address is a part of the fingerprint, so an upgrade must not build everything again.
        assert config[name] == {"type": "database", "url": before}
        assert BaseConnection.parse({**config[name], **secrets.get(name, {})}).address() == before
    client = client_of(owner)
    for name, args in (
        ("connection-list", ["shop"]),
        ("lent-connection-list", ["shop"]),
        ("shared-connection-list", []),
    ):
        text = client.get(reverse(f"api:connections:{name}", args=args)).content.decode()
        assert (OPEN[before] in text, "hu/sh" in text, "hu%2" in text) == (True, False, False), name
    listed = client.get(reverse("api:connections:connection-list", args=["shop"])).json()["connections"]
    assert [item["bindings"][0]["secrets"] for item in listed if item["name"] == "crm"] == [["password"]]


def test_it_moves_to_the_secrets_when_somebody_saves_it(shop, before):
    """The form sends back what it was shown."""
    binding = connection_set(
        project=shop, name="crm", description="New", bindings={"prod": crm(OPEN[before])}
    ).bindings.get()
    assert (binding.config, binding.secrets) == ({"url": OPEN[before]}, {"password": "hu/sh"})
    address = make_url(BaseConnection.parse({"type": "database", **binding.config, **binding.secrets}).address())
    assert "hu/sh" in (address.password, address.query.get("password"))
    with database.cursor() as cursor:
        cursor.execute("SELECT config, secrets FROM connections_binding WHERE type = 'database'")
        assert "hu/sh" not in str(cursor.fetchall())


def test_it_goes_to_no_other_address_and_into_no_copy(shop, owner, before):
    with pytest.raises(ApplicationError, match="given again: password"):
        connection_set(project=shop, name="crm", description="", bindings={"prod": crm("postgresql://etl@evil/crm")})
    other = project_create(slug="other", actor=owner)
    assert "crm" in connections_copy(source=shop, target=other)
    copied = Binding.objects.get(connection__project=other, connection__name="crm")
    assert (copied.config, copied.secrets) == ({"url": OPEN[before]}, {})
