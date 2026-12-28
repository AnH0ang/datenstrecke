import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.server.domain.projects.changes import change_get
from datenstrecke.server.domain.projects.schemas import MergeRequestInput
from datenstrecke.server.domain.projects.services.branches import BranchService
from datenstrecke.server.domain.projects.services.merge_requests import MergeRequestService
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem, reason
from datenstrecke.server.tests.work import CODE, PATH, save


@pytest.fixture
def branches(db_session):
    return BranchService(db_session)


@pytest.mark.parametrize("name", ["prod", "a..b", "-x", "a//b", "x.lock", "a b", "refs/@{1}"])
async def test_branch_names(shop, branches, name):
    with pytest.raises(ApplicationError):
        await branches.make(shop, name)


async def test_conflicts_are_shown_and_resolved(shop, owner, branches):
    await branches.make(shop, "other")
    await save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    await save(shop, owner, FLOW.replace("SUM(amount)", "MIN(amount)"), branch="other")
    await branches.merge(shop, "other", owner)
    conflicts = change_get("shop", "work").conflicts
    assert "<<<<<<<" in conflicts[PATH]
    with pytest.raises(ApplicationError, match="Both sides"):
        await branches.refresh(shop, "work", {}, owner)
    with pytest.raises(ApplicationError, match="markers"):
        await branches.refresh(shop, "work", conflicts, owner)
    with pytest.raises(ApplicationError, match="Update the branch first"):
        await branches.merge(shop, "work", owner)
    await branches.refresh(shop, "work", {PATH: FLOW.replace("SUM(amount)", "AVG(amount)")}, owner)
    assert change_get("shop", "work").conflicts == {}
    await branches.merge(shop, "work", owner)
    assert "AVG(amount)" in repositories.file_read("shop", "main", PATH)[0]


async def test_main_stays(shop, owner, branches):
    await branches.remove(shop, "work")
    assert repositories.branch_names("shop") == ["main"]
    for refused in (
        branches.remove(shop, "main"),
        branches.refresh(shop, "main", {}, owner),
        branches.merge(shop, "main", owner),
    ):
        with pytest.raises(ApplicationError) as caught:
            await refused
        assert caught.value.code == "protected_branch"


async def test_a_resolution_with_new_code_needs_the_scope_for_code(shop, owner, branches, client_of, make):
    await branches.make(shop, "other")
    for branch, total, factor in (("work", "MAX", 2), ("other", "MIN", 3)):
        await save(shop, owner, "x = 1\n" * factor, branch=branch, path="steps/a.py", base=None)
        text = FLOW.replace("SUM", total) + CODE.replace("* 2", f"* {factor}")
        await save(shop, owner, text, branch=branch)
    await branches.merge(shop, "other", owner)
    await make.session.commit()
    client = await client_of(await make.member(shop, "analyst", "dev"))

    async def resolve(factor, step):
        resolutions = {PATH: FLOW + CODE.replace("* 2", f"* {factor}"), "steps/a.py": step}
        return await client.post("/projects/shop/branches/update", json={"branch": "work", "resolutions": resolutions})

    assert reason(await resolve(4, "x = 1\n" * 2)) == (403, "Missing scope code:write")
    assert (await resolve(3, "import os\n")).status_code == 403
    # The code of either side is no new code.
    assert (await resolve(3, "x = 1\n" * 2)).status_code == 200


async def test_branches_come_and_go_over_the_api(shop, owner, client_of):
    client = await client_of(owner)
    made = await posted(client, "/projects/shop/branches/create", name="other")
    assert made == {"name": "other", "commit": repositories.commit_get("shop", "main").id}
    assert problem(await client.post("/projects/shop/branches/create", json={"name": "other"})) == (
        400,
        "branch_exists",
    )
    found = (await got(client, "/projects/shop/branches"))["branches"]
    assert {(item["name"], item["environment"], item["protected"]) for item in found} == {
        ("main", "prod", True),
        ("work", "work", False),
        ("other", "other", False),
    }
    assert await posted(client, "/projects/shop/branches/delete", name="other") == {"deleted": True}


async def test_a_branch_has_one_open_request(shop, owner, make, db_session):
    requests = MergeRequestService(db_session)
    first = await requests.define(shop, MergeRequestInput("work", "One"), actor=owner)
    second = await requests.define(shop, MergeRequestInput("work", "Two"), actor=await make.user())
    assert (first.id, second.title, second.author_id) == (second.id, "Two", owner.id)
    for branch in ("main", "nope"):
        with pytest.raises(ApplicationError, match="No branch"):
            await requests.define(shop, MergeRequestInput(branch, "One"), actor=owner)


async def test_the_request_names_the_merge(shop, owner, branches, db_session, client_of):
    await save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    client = await client_of(owner)
    await posted(client, "/projects/shop/merge-request", branch="work", title="Take the largest")
    change = await got(client, "/projects/shop/change?branch=work")
    assert (change["request"]["title"], change["request"]["author"]) == ("Take the largest", "Olga")
    request = await MergeRequestService(db_session).opened(shop, "work")
    commit = await branches.merge(shop, "work", owner)
    assert (request.status, request.merged_by_id, request.merged_commit) == ("merged", owner.id, commit)
    assert "Take the largest" in [item.message for item in repositories.commit_list("shop", "main")]


async def test_a_deleted_branch_closes_its_request(shop, owner, branches, db_session):
    request = await MergeRequestService(db_session).define(shop, MergeRequestInput("work", "One"), actor=owner)
    await branches.remove(shop, "work")
    await db_session.refresh(request)
    assert request.status == "closed"
