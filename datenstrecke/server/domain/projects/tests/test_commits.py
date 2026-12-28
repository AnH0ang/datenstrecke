import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.server.domain.projects.files import commit_has_code
from datenstrecke.server.domain.projects.services.commits import file_merge
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, reason
from datenstrecke.server.tests.work import CODE, PATH, hash_of, save

COMMITS = "/projects/shop/commits"


async def test_a_save_is_formatted_and_committed(shop, owner):
    done = await save(shop, owner, FLOW.replace("    type: query\n", "").replace(
        "    outputs: {data: totals}\n", "    outputs: {data: totals}   # sums\n    type: query\n"))  # fmt: skip
    assert done.changed
    text = done.files[0].content
    assert text.index("type: query") < text.index("inputs: {data: orders}")
    assert "# sums" in text
    assert repositories.commit_list("shop", "work")[0].author == "Olga"


async def test_the_same_text_makes_no_commit(shop, owner):
    assert not (await save(shop, owner, FLOW)).changed


async def test_main_is_protected(shop, owner):
    with pytest.raises(ApplicationError, match="through a publish"):
        await save(shop, owner, FLOW, branch="main")


async def test_a_stale_hash_is_refused_and_can_be_merged(shop, owner):
    base = hash_of()
    await save(shop, owner, FLOW.replace("orders.parquet", "orders2.parquet"))
    mine = FLOW.replace("out/totals.parquet", "out/mine.parquet")
    with pytest.raises(ApplicationError) as caught:
        await save(shop, owner, mine, base=base)
    assert caught.value.code == "stale_file"
    merged = file_merge("shop", "work", PATH, base, mine)
    assert not merged.conflict
    assert "orders2.parquet" in merged.content
    assert "out/mine.parquet" in merged.content
    assert (await save(shop, owner, merged.content, base=merged.base_hash)).changed


async def test_an_invalid_flow_is_refused_with_its_line(shop, owner):
    message = r"flows/main.yaml:17: sum_up: No dataset order. Did you mean orders\?"
    with pytest.raises(ApplicationError, match=message):
        await save(shop, owner, FLOW.replace("inputs: {data: orders}", "inputs: {data: order}"))
    with pytest.raises(ApplicationError, match=r"pyproject\.toml"):
        await save(shop, owner, "[project", path="pyproject.toml")


@pytest.mark.parametrize("path", ["../x.yaml", "/etc/passwd", ".git/config", "a/../../b"])
async def test_paths_stay_in_the_repository(shop, owner, path):
    with pytest.raises(ApplicationError, match="not a valid path"):
        await save(shop, owner, "x", path=path, base=None)


async def test_code_needs_its_own_scope(shop, client_of, make):
    client = await client_of(await make.member(shop, "analyst", "dev"))
    code = {"branch": "work", "files": [{"path": "steps/a.py", "content": "x = 1\n"}]}
    assert reason(await client.post(COMMITS, json=code)) == (403, "Missing scope code:write")
    await posted(client, COMMITS, branch="work", files=[{"path": "flows/new.yaml", "content": "transforms: {}\n"}])
    viewer = await client_of(await make.member(shop, "viewer"))
    flow = {"branch": "work", "files": [{"path": PATH, "content": FLOW}]}
    assert reason(await viewer.post(COMMITS, json=flow)) == (403, "Missing scope flow:write")


async def test_undoing_code_needs_the_same_scope(shop, owner, client_of, make):
    code = (await save(shop, owner, "x = 1\n", path="steps/a.py", base=None)).commit
    flow = (await save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))).commit
    client = await client_of(await make.member(shop, "analyst", "dev"))
    refused = await client.post(f"{COMMITS}/revert", json={"branch": "work", "commit": code})
    assert reason(refused) == (403, "Missing scope code:write")
    await posted(client, f"{COMMITS}/revert", branch="work", commit=flow)
    await posted(await client_of(owner), f"{COMMITS}/revert", branch="work", commit=code)


async def test_code_in_a_flow_needs_the_scope_for_code(shop, owner, client_of, make):
    client = await client_of(await make.member(shop, "analyst", "dev"))

    async def commit(text):
        files = [{"path": PATH, "content": text, "base_hash": hash_of()}]
        return await client.post(COMMITS, json={"branch": "work", "files": files})

    assert reason(await commit(FLOW + CODE)) == (403, "Missing scope code:write")
    await save(shop, owner, FLOW + CODE)
    # Everything around the code is a flow like any other, and code may leave without the scope.
    around = (FLOW + CODE).replace("SUM(amount)", "MAX(amount)").replace("double:", "twice:")
    assert (await commit(around)).status_code == 200
    assert (await commit((FLOW + CODE).replace("* 2", "* 3"))).status_code == 403
    assert (await commit(FLOW)).status_code == 200


async def test_undoing_brings_code_back_only_with_the_scope(shop, owner, client_of, make):
    await save(shop, owner, FLOW + CODE)
    around = (await save(shop, owner, (FLOW + CODE).replace("SUM(amount)", "MAX(amount)"))).commit
    inside = (FLOW + CODE).replace("SUM(amount)", "MAX(amount)").replace("* 2", "* 3")
    inside = (await save(shop, owner, inside)).commit
    client = await client_of(await make.member(shop, "analyst", "dev"))
    undo = {"branch": "work", "commit": inside}
    assert (await client.post(f"{COMMITS}/revert", json=undo)).status_code == 403
    await posted(client, f"{COMMITS}/revert", branch="work", commit=around)


async def test_commits_are_listed_and_know_their_code(shop, owner, client_of):
    flow = (await save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))).commit
    code = (await save(shop, owner, "x = 1\n", path="steps/a.py", base=None)).commit
    listed = (await got(await client_of(owner), "/projects/shop/history?ref=work"))["commits"]
    assert [commit["id"] for commit in listed][:2] == [code, flow]
    assert commit_has_code("shop", code)
    assert not commit_has_code("shop", flow)


async def test_a_commit_that_takes_code_out_of_a_flow_has_code(shop, owner):
    added = (await save(shop, owner, FLOW + CODE)).commit
    removed = (await save(shop, owner, FLOW)).commit
    # Undoing the first one only takes code away.
    assert not commit_has_code("shop", added)
    assert commit_has_code("shop", removed)
