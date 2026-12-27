import httpx
import pytest
from django.db import connection as database

from datenstrecke.connections.models import Binding
from datenstrecke.connections.selectors import connection_resolve
from datenstrecke.connections.services import channel_send, channel_set, connection_set
from datenstrecke.core.exceptions import ApplicationError

S3 = {"type": "s3", "bucket": "lake", "region": "eu-central-1", "access_key_id": "AK", "secret_access_key": "hush"}


def test_secrets_are_encrypted_and_never_read_back(shop, owner, client_of):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    with database.cursor() as cursor:
        cursor.execute("SELECT secrets FROM connections_binding WHERE type = 's3'")
        assert "hush" not in str(cursor.fetchone())
    text = client_of(owner).get("/api/v1/projects/shop/connections").content.decode()
    assert "hush" not in text
    assert '"secrets":["secret_access_key"]' in text


def test_a_left_out_secret_keeps_its_value(shop):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    changed = {key: value for key, value in S3.items() if key != "secret_access_key"} | {"bucket": "lake2"}
    connection_set(project=shop, name="lake", description="", bindings={"prod": changed})
    binding = Binding.objects.get(type="s3")
    assert binding.config["bucket"] == "lake2"
    assert binding.secrets == {"secret_access_key": "hush"}


def test_payloads_hold_no_secrets(shop):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    bindings, secrets = connection_resolve(project=shop, environment="prod")
    assert "hush" not in str(bindings)
    assert secrets == {"DATENSTRECKE_SECRET_LAKE_SECRET_ACCESS_KEY": "hush"}


def test_a_branch_has_no_prod_binding(shop):
    connection_set(project=shop, name="lake", description="", bindings={"prod": S3})
    bindings, secrets = connection_resolve(project=shop, environment="work")
    assert "lake" not in bindings
    assert secrets == {}


@pytest.mark.parametrize("root", ["../other", "/etc", "a/../../x"])
def test_local_folders_stay_in_the_project(shop, root):
    if root == "/etc":
        binding = connection_set(
            project=shop, name="x", description="", bindings={"dev": {"type": "local", "root": root}}
        )
        assert binding.bindings.get().config["root"].endswith("/data/shop/etc")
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


def test_the_address_of_a_webhook_is_a_secret(shop):
    channel = channel_set(
        project=shop, name="ml-alerts", kind="slack", target="", url="https://hooks.example.com/T/secret"
    )
    assert channel.target == "hooks.example.com"
    assert channel_set(project=shop, name="ml-alerts", kind="slack", target="", url="").secrets == channel.secrets


def test_an_error_of_a_webhook_does_not_show_its_address(shop, monkeypatch):
    channel = channel_set(
        project=shop, name="hook", kind="webhook", target="", url="https://hooks.example.com/T/secret"
    )
    monkeypatch.setattr(httpx, "post", lambda url, **_: httpx.Response(500, request=httpx.Request("POST", url)))
    assert not channel_send(channel=channel, title="", text="", event={})
    assert channel.send_error == "The channel answered 500 Internal Server Error"
