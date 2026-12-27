from django.urls import reverse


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


def test_a_channel_is_set_and_deleted(shop, owner, client_of):
    client, address = client_of(owner), reverse("api:connections:channel-set", args=["shop", "team"])
    body = {"kind": "email", "target": "team@example.com"}
    assert client.post(address, body, format="json").json()["target"] == "team@example.com"
    channels = reverse("api:connections:channel-list", args=["shop"])
    assert [item["name"] for item in client.get(channels).json()["channels"]] == ["team"]
    client.post(reverse("api:connections:channel-delete", args=["shop", "team"]))
    assert client.get(channels).json() == {"channels": []}
