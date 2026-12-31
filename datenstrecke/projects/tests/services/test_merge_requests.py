import pytest

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MergeRequest
from datenstrecke.projects.services.branches import branch_delete, branch_merge
from datenstrecke.projects.services.merge_requests import merge_request_set
from datenstrecke.projects.tests.utils import folder_of, save
from datenstrecke.users.tests.factories import UserFactory


def test_a_branch_has_one_open_request(shop, owner):
    values = {"project": shop, "branch": "work", "description": ""}
    first = merge_request_set(**values, title="One", actor=owner)
    second = merge_request_set(**values, title="Two", actor=UserFactory())
    second.refresh_from_db()
    assert (first.id, second.title, second.author) == (second.id, "Two", owner)


def test_the_request_names_the_merge(shop, owner):
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    request = merge_request_set(project=shop, branch="work", title="Take the largest", description="", actor=owner)
    commit = branch_merge(project=shop, branch="work", commit="work", actor=owner)
    request.refresh_from_db()
    assert (request.status, request.merged_by, request.merged_commit) == ("merged", owner, commit)
    assert "Take the largest" in [item.message for item in repositories.commit_list(folder_of("shop"), "main")]


def test_a_deleted_branch_closes_its_request(shop, owner):
    request = merge_request_set(project=shop, branch="work", title="One", description="", actor=owner)
    branch_delete(project=shop, name="work")
    request.refresh_from_db()
    assert request.status == MergeRequest.Status.CLOSED


@pytest.mark.parametrize("branch", ["main", "nope"])
def test_only_branches_have_requests(shop, owner, branch):
    with pytest.raises(ApplicationError, match="No branch"):
        merge_request_set(project=shop, branch=branch, title="One", description="", actor=owner)
