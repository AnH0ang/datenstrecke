from datenstrecke.conftest import FLOW
from datenstrecke.projects.selectors.commits import commit_has_code, commit_list
from datenstrecke.projects.tests.utils import CODE, save


def test_commits_are_listed_and_know_their_code(shop, owner):
    flow = save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)")).commit
    code = save(shop, owner, "x = 1\n", path="steps/a.py", base=None).commit
    assert [commit.id for commit in commit_list(project=shop, ref="work")][:2] == [code, flow]
    assert commit_has_code(project=shop, commit=code)
    assert not commit_has_code(project=shop, commit=flow)


def test_a_commit_that_takes_code_out_of_a_flow_has_code(shop, owner):
    added = save(shop, owner, FLOW + CODE).commit
    removed = save(shop, owner, FLOW).commit
    # Undoing the first one only takes code away.
    assert not commit_has_code(project=shop, commit=added)
    assert commit_has_code(project=shop, commit=removed)
