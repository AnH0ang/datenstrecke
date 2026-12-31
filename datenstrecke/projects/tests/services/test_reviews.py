import pytest

from datenstrecke.authentication.models import Token
from datenstrecke.authentication.tests.utils import service_sign_in
from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import BranchApproval
from datenstrecke.projects.selectors.reviews import branch_review_get
from datenstrecke.projects.services.branches import branch_update
from datenstrecke.projects.services.commits import commit_revert
from datenstrecke.projects.services.reviews import branch_approve
from datenstrecke.projects.tests.utils import folder_of, rules_set, save
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.users.models import User
from datenstrecke.users.tests.factories import UserFactory


def head(branch="work"):
    return repositories.commit_get(folder_of("shop"), branch).id


def approve(project, actor, commit=None):
    return branch_approve(project=project, branch="work", commit=commit or head(), comment="", actor=actor)


def missing(project):
    return branch_review_get(project=project, branch="work", commit=head()).missing


def test_somebody_else_approves(shop, owner):
    rules_set(shop, "publish: true")
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    assert missing(shop)
    with pytest.raises(ApplicationError, match="You have a commit on work"):
        approve(shop, owner)
    approve(shop, UserFactory())
    assert not missing(shop)


def test_an_author_is_known_by_the_address_in_any_spelling(shop, owner):
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    owner.email = "Owner@Example.com"
    with pytest.raises(ApplicationError, match="You have a commit on work"):
        approve(shop, owner)


def test_a_newer_commit_needs_a_new_approval(shop, owner):
    rules_set(shop, "publish: true")
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    looked_at, reviewer = head(), UserFactory()
    approve(shop, reviewer)
    save(shop, owner, FLOW.replace("SUM(amount)", "MIN(amount)"))
    assert missing(shop)
    with pytest.raises(ApplicationError, match="newer commit"):
        approve(shop, reviewer, looked_at)
    approve(shop, reviewer)
    assert not missing(shop)


def test_an_update_from_main_needs_a_new_approval(shop, owner):
    rules_set(shop, "publish: true")
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    reviewer = UserFactory()
    approve(shop, reviewer)
    repositories.commit_write(
        folder_of("shop"), "main", {"README.md": "Orders\n"}, "Describe", "Olga", "owner@example.com"
    )
    branch_update(project=shop, branch="work", resolutions={}, actor=reviewer)
    assert missing(shop)
    # Whoever resolves conflicts writes a part of the branch, so an update makes an author.
    with pytest.raises(ApplicationError, match="You have a commit on work"):
        approve(shop, reviewer)


def test_a_second_approval_of_the_same_commit_only_changes_the_comment(shop, owner):
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    reviewer = UserFactory()
    approve(shop, reviewer)
    branch_approve(project=shop, branch="work", commit=head(), comment="Looks right", actor=reviewer)
    assert BranchApproval.objects.get().comment == "Looks right"


def test_only_a_person_approves_and_only_a_branch_with_changes(shop, owner):
    with pytest.raises(ApplicationError, match="changes nothing"):
        approve(shop, UserFactory())
    with pytest.raises(ApplicationError, match="No branch main"):
        branch_approve(project=shop, branch="main", commit=head("main"), comment="", actor=UserFactory())
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    with pytest.raises(ApplicationError, match="Only a person"):
        approve(shop, UserFactory(kind=User.Kind.SERVICE, email=""))


def test_whoever_made_a_service_token_stands_behind_its_commits(shop, owner):
    rules_set(shop, "publish: true")
    save(shop, service_sign_in(shop, owner), FLOW.replace("SUM(amount)", "MAX(amount)"))
    # The commit keeps the fact, so nobody gets rid of it by revoking the token.
    Token.objects.all().delete()
    written = repositories.commit_get(folder_of("shop"), "work")
    assert (written.author, written.email, written.committer) == ("ci", "datenstrecke@localhost", owner.email)
    with pytest.raises(ApplicationError, match="or made the token that wrote one") as refused:
        approve(shop, owner)
    assert refused.value.code == "own_branch"
    assert missing(shop)
    approve(shop, UserFactory())
    assert not missing(shop)


@pytest.mark.parametrize("change", ["revert", "update"])
def test_a_revert_and_an_update_with_a_service_token_count_as_well(shop, owner, change):
    save(shop, UserFactory(), FLOW.replace("SUM(amount)", "MAX(amount)"))
    account = service_sign_in(shop, owner)
    if change == "revert":
        commit_revert(project=shop, branch="work", commit=head(), actor=account)
    else:
        repositories.commit_write(
            folder_of("shop"), "main", {"README.md": "Orders\n"}, "Describe", "Pat", "pat@example.com"
        )
        branch_update(project=shop, branch="work", resolutions={}, actor=account)
    with pytest.raises(ApplicationError, match="or made the token"):
        approve(shop, owner)


def test_nobody_approves_a_commit_that_no_person_stands_behind(shop, owner):
    rules_set(shop, "publish: true")
    save(shop, owner, FLOW.replace("SUM(amount)", "MAX(amount)"))
    # As with a token from before datenstrecke recorded who made it.
    account = service_sign_in(shop, owner)
    account.token_maker = None
    reviewer = UserFactory()
    approve(shop, reviewer)
    save(shop, account, FLOW.replace("SUM(amount)", "MIN(amount)"))
    with pytest.raises(ApplicationError, match="Nobody can approve work") as refused:
        approve(shop, reviewer)
    assert refused.value.code == "nameless_commit"
    assert missing(shop)
    with pytest.raises(ApplicationError, match="Nobody can approve work"):
        branch_publish(project=shop, branch="work", build=False, actor=owner)
