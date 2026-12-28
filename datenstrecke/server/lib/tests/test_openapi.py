import yaml

from datenstrecke.server.lib.openapi import document_of, document_write
from datenstrecke.server.settings import ROOT


def test_every_operation_says_what_it_does(app):
    operations = [operation for path in document_of(app)["paths"].values() for operation in path.values()]
    assert len(operations) == 123
    assert [item["operationId"] for item in operations if not item.get("description")] == []


def test_files_are_no_json(app):
    paths = document_of(app)["paths"]
    export = paths["/projects/{project}/nodes/{node}/data"]["get"]["responses"]["200"]["content"]
    assert len(export) == 3
    assert {part["schema"]["format"] for part in export.values()} == {"binary"}


def test_the_client_of_the_studio_is_made_from_this_api(app):
    """Run `just gen-api-client` after an operation has changed."""
    assert yaml.safe_load((ROOT / "frontend/openapi.yaml").read_text()) == yaml.safe_load(document_write(app))


async def test_the_document_can_be_downloaded(owner, client_of):
    found = await (await client_of(owner)).get("/schema/openapi.yaml")
    assert yaml.safe_load(found.text)["info"]["title"] == "datenstrecke"
