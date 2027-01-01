from django.urls import reverse

from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.users.tests.factories import UserFactory


def test_a_connection_is_set_listed_tested_and_deleted(shop, owner, client_of, inline):
    client = client_of(owner)
    (shop.data_folder / "more").mkdir()
    body = {"description": "More", "prod": {"type": "local", "root": "more"}}
    made = client.post(reverse("api:connections:connection-set", args=["shop", "more"]), body, format="json").json()
    assert (made["name"], made["used_by"], [item["kind"] for item in made["bindings"]]) == ("more", [], ["prod"])
    listed = client.get(reverse("api:connections:connection-list", args=["shop"])).json()["connections"]
    assert {item["name"]: item["used_by"] for item in listed} == {"files": ["orders", "out"], "more": []}
    address = reverse("api:connections:connection-test", args=["shop", "more"])
    assert client.post(address, {"kind": "prod"}, format="json").json() == {"ok": True, "error": "", "entries": 0}
    assert client.post(reverse("api:connections:connection-delete", args=["shop", "more"])).status_code == 200
    assert client.post(address, {"kind": "prod"}, format="json").status_code == 404


def test_the_files_of_a_connection_can_be_browsed(shop, owner, client_of, inline):
    client, address = client_of(owner), "api:connections:connection-browse"
    found = client.get(reverse(address, args=["shop", "files"], query={"env": "work"})).json()["entries"]
    assert [entry["name"] for entry in found] == ["orders.parquet"]
    unknown = client.get(reverse(address, args=["shop", "files"], query={"env": "nope"}))
    assert unknown.json()["errors"][0]["code"] == "unknown_ref"


def test_a_look_at_a_file_says_how_to_read_it(shop, owner, client_of, inline):
    client = client_of(owner)
    uploads = shop.data_folder / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    (uploads / "sales.csv").write_bytes("Käufer;Umsatz\nMüller;1.234,50\n".encode("cp1252"))

    def look(**query):
        address = reverse("api:connections:file-look", args=["shop", "project"], query={"env": "work", **query})
        return client.get(address)

    found = look(path="sales.csv").json()
    assert found["options"] == {"separator": ";", "encoding": "cp1252", "decimal_comma": True, "thousands": "."}
    assert found["lines"][1] == {"number": 2, "cells": ["Müller", "1.234,50"]}
    assert (found["header"], found["sheets"], found["unsure"]) == (1, [], [])
    assert look(path="none.csv").json()["errors"][0]["detail"] == "No file at none.csv"
    assert look(path="sales.csv", kind="pdf").status_code == 400


def test_only_who_writes_flows_may_look_at_any_file(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="operator", project=shop)
    address = reverse("api:connections:file-look", args=["shop", "project"])
    answer = client_of(user).get(address, {"env": "prod", "path": "sales.csv"})
    assert answer.status_code == 403


def test_a_channel_is_set_and_deleted(shop, owner, client_of):
    client, address = client_of(owner), reverse("api:connections:channel-set", args=["shop", "team"])
    body = {"kind": "email", "target": "team@example.com"}
    assert client.post(address, body, format="json").json()["target"] == "team@example.com"
    channels = reverse("api:connections:channel-list", args=["shop"])
    assert [item["name"] for item in client.get(channels).json()["channels"]] == ["team"]
    client.post(reverse("api:connections:channel-delete", args=["shop", "team"]))
    assert client.get(channels).json() == {"channels": []}


def test_an_administrator_keeps_a_connection_for_projects(shop, owner, client_of):
    client = client_of(owner)
    body = {
        "projects": ["shop"],
        "prod": {"type": "rest", "url": "https://api.test", "sign_in": "bearer", "token": "hush"},
    }
    address = reverse("api:connections:shared-connection-set", args=["crm"])
    assert client.post(address, body, format="json").json() == {
        "name": "crm",
        "bindings": [{"kind": "prod", "type": "rest"}],
    }
    set_there = reverse("api:connections:connection-set", args=["shop", "customers"])
    [binding] = client.post(set_there, {"prod": {"shared": "crm"}}, format="json").json()["bindings"]
    assert (binding["shared"], binding["type"], binding["config"]["url"]) == ("crm", "rest", "https://api.test")
    assert (binding["secrets"], binding["refusal"]) == ([], "")
    listed = client.get(reverse("api:connections:shared-connection-list"))
    [found] = listed.json()["connections"]
    assert (found["projects"], found["everywhere"], found["bindings"][0]["secrets"]) == (["shop"], False, ["token"])
    assert found["users"] == [{"project": "shop", "connection": "customers", "kind": "prod", "refusal": ""}]
    lent = client.get(reverse("api:connections:lent-connection-list", args=["shop"]))
    assert [item["name"] for item in lent.json()["connections"]] == ["crm"]
    assert "hush" not in f"{listed.content} {lent.content}"
    delete = reverse("api:connections:shared-connection-delete", args=["crm"])
    assert client.post(delete).json()["errors"][0]["code"] == "in_use"
    assert client.post(delete, {"despite_projects": True}, format="json").json() == {"deleted": True}


def test_only_an_administrator_of_the_instance_sees_them_all(shop, client_of):
    user = UserFactory()
    BindingFactory(user=user, role_name="admin", project=shop)
    client = client_of(user)
    assert client.get(reverse("api:connections:shared-connection-list")).status_code == 403
    for name in ("set", "delete", "test"):
        address = reverse(f"api:connections:shared-connection-{name}", args=["crm"])
        assert client.post(address, {}, format="json").status_code == 403
    assert client.get(reverse("api:connections:lent-connection-list", args=["shop"])).json() == {"connections": []}
