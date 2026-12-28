import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.server.domain.projects.definitions import definition_get
from datenstrecke.server.domain.projects.files import code_is_new, file_get, file_list, flow_file_list, path_is_code
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem
from datenstrecke.server.tests.work import CODE, PATH, hash_of, save


async def test_files_are_listed_at_one_commit(shop):
    listing = file_list("shop", "work")
    assert listing.commit == repositories.commit_get("shop", "work").id
    assert {"datenstrecke.yaml", PATH, "uv.lock"} <= {file.path for file in listing.files}


async def test_the_editor_gets_the_manifest_and_the_flows(shop):
    listing = flow_file_list("shop", "work")
    assert [file.path for file in listing.files] == ["datenstrecke.yaml", PATH]
    assert listing.files[1] == file_get("shop", "work", PATH)
    assert listing.files[1].content == FLOW


async def test_unknown_files_and_branches(shop):
    with pytest.raises(ApplicationError, match="No file nope"):
        file_get("shop", "work", "nope")
    with pytest.raises(ApplicationError, match="No branch or commit nope"):
        file_list("shop", "nope")


async def test_files_are_read_and_merged_over_the_api(shop, owner, client_of):
    client, files = await client_of(owner), "/projects/shop/files"
    found = await got(client, f"{files}/{PATH}?ref=work")
    assert found == {"path": PATH, "hash": hash_of(), "content": FLOW}
    assert problem(await client.get(f"{files}/flows/nope.yaml")) == (400, "unknown_file")
    assert PATH in {file["path"] for file in (await got(client, files))["files"]}
    assert len((await got(client, "/projects/shop/flow-files"))["files"]) == 2
    text = FLOW.replace("SUM", "MAX") + "\n"
    merged = await posted(client, f"{files}/merge", branch="work", path=PATH, base_hash=hash_of(), content=text)
    assert merged == {"content": text, "conflict": False, "base_hash": hash_of()}


@pytest.mark.parametrize("path", ["steps/a.py", "uv.lock", "pyproject.toml", "notebooks/a.py"])
def test_what_runs_is_code(path):
    assert path_is_code(path)


@pytest.mark.parametrize("path", ["datenstrecke.yaml", "flows/a.yaml", "tests/a.csv"])
def test_what_is_only_read_is_no_code(path):
    assert not path_is_code(path)


async def test_code_is_new_when_no_version_has_it(shop, owner):
    await save(shop, owner, FLOW + CODE)
    assert not code_is_new("shop", ["work"], {})
    assert not code_is_new("shop", ["work"], {PATH: FLOW.replace("SUM", "MAX") + CODE})
    assert not code_is_new("shop", ["work"], {PATH: None})
    assert code_is_new("shop", ["work"], {PATH: FLOW + CODE.replace("* 2", "* 3")})
    assert code_is_new("shop", ["main"], {PATH: FLOW + CODE})
    assert not code_is_new("shop", ["main", "work"], {PATH: FLOW + CODE})


async def test_a_commit_is_parsed_once(shop, owner):
    first = await definition_get(shop, "work")
    assert await definition_get(shop, "main") is first
    await save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    assert await definition_get(shop, "work") is not first
    assert await definition_get(shop, "main") is first
