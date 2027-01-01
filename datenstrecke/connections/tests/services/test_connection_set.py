import pytest
from django.db import connection as database
from django.urls import reverse

from datenstrecke.connections.models import Binding
from datenstrecke.connections.services.connections import connection_set
from datenstrecke.core.exceptions import ApplicationError

S3 = {"type": "s3", "bucket": "lake", "region": "eu-central-1", "access_key_id": "AK", "secret_access_key": "hush"}


def test_secrets_are_encrypted_and_never_read_back(shop, owner, client_of):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    with database.cursor() as cursor:
        cursor.execute("SELECT secrets FROM connections_binding WHERE type = 's3'")
        assert "hush" not in str(cursor.fetchone())
    text = client_of(owner).get(reverse("api:connections:connection-list", args=["shop"])).content.decode()
    assert "hush" not in text
    assert '"secrets":["secret_access_key"]' in text


def test_a_left_out_secret_keeps_its_value(shop):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    changed = {key: value for key, value in S3.items() if key != "secret_access_key"} | {"bucket": "lake2"}
    connection_set(project=shop, name="lake", description="", bindings={"prod": changed})
    binding = Binding.objects.get(type="s3")
    assert binding.config["bucket"] == "lake2"
    assert binding.secrets == {"secret_access_key": "hush"}


@pytest.mark.parametrize("root", ["../other", "/etc", "a/../../x"])
def test_local_folders_stay_in_the_project(shop, root):
    if root == "/etc":
        binding = connection_set(
            project=shop, name="x", description="", bindings={"dev": {"type": "local", "root": root}}
        )
        assert binding.bindings.get().config["root"].endswith(f"/data/{shop.folder}/etc")
        return
    with pytest.raises(ApplicationError, match="must stay inside"):
        connection_set(project=shop, name="x", description="", bindings={"dev": {"type": "local", "root": root}})


def test_bad_connections_are_refused(shop):
    with pytest.raises(ApplicationError, match="Unknown connection type"):
        connection_set(project=shop, name="x", description="", bindings={"dev": {"type": "ftp"}})
    with pytest.raises(ApplicationError, match="bucket"):
        connection_set(project=shop, name="x", description="", bindings={"dev": {"type": "s3"}})
    with pytest.raises(ApplicationError, match="built in"):
        connection_set(project=shop, name="project", description="", bindings={})


def test_a_database_keeps_its_secrets_apart_and_numbers_come_as_text(shop):
    given = {"type": "snowflake", "account": "acme-one", "database": "SHOP", "user": "etl", "private_key": "PEM"}
    server = {"type": "mysql", "host": "db", "port": "3307", "database": "shop", "user": "etl", "password": "hush"}
    connection = connection_set(project=shop, name="crm", description="", bindings={"prod": given, "dev": server})
    prod, dev = connection.bindings.get(kind="prod"), connection.bindings.get(kind="dev")
    assert (prod.secrets, "private_key" in prod.config) == ({"private_key": "PEM"}, False)
    assert (dev.secrets, dev.config["port"]) == ({"password": "hush"}, "3307")
    with pytest.raises(ApplicationError, match="port"):
        connection_set(project=shop, name="crm", description="", bindings={"dev": {**server, "port": "x"}})
    with pytest.raises(ApplicationError, match="encryption"):
        connection_set(project=shop, name="crm", description="", bindings={"dev": {**server, "encryption": "maybe"}})
