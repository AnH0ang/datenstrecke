from datenstrecke.server.tests.client import got, posted, problem

UPLOADS = "/projects/shop/uploads"


async def test_a_file_comes_and_goes(server, make, owner, client_of):
    project, client = await make.project(slug="shop"), await client_of(owner)
    assert await got(client, UPLOADS) == {"files": []}
    # Larger than what a server would keep in memory.
    content = b"id\n" + b"1\n" * 1_500_000
    sent = await client.post(f"{UPLOADS}/create", files={"file": ("orders.csv", content)})
    assert (sent.status_code, sent.json()) == (200, {"name": "orders.csv"})
    assert (project.data_folder / "uploads/orders.csv").read_bytes() == content
    assert await got(client, UPLOADS) == {"files": [{"name": "orders.csv", "size": len(content)}]}
    assert await posted(client, f"{UPLOADS}/delete", name="orders.csv") == {"deleted": True}
    assert await got(client, UPLOADS) == {"files": []}


async def test_names_are_checked(server, make, owner, client_of):
    await make.project(slug="shop")
    client = await client_of(owner)
    assert problem(await client.post(f"{UPLOADS}/create", files={"file": (".env", b"")})) == (400, "invalid_path")
    assert problem(await client.post(f"{UPLOADS}/delete", json={"name": "../orders.csv"})) == (400, "unknown_file")
