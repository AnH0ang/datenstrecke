"""Asking people to look at a branch, their answers, and who hears of it."""

import pytest
from django.contrib.auth.models import Group

from datenstrecke.access.selectors.colleagues import colleague_list
from datenstrecke.access.tests.factories import BindingFactory
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import mail
from datenstrecke.projects import repositories
from datenstrecke.projects.models import BranchApproval, ReviewRequest
from datenstrecke.projects.selectors.reviews import branch_review_get
from datenstrecke.projects.services.branches import branch_delete, branch_merge
from datenstrecke.projects.services.reviews import (
    branch_approve,
    branch_name,
    review_ask,
    review_refuse,
    review_withdraw,
)
from datenstrecke.runs.selectors.inbox import inbox_list
from datenstrecke.runs.tests.utils import edit
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def pat(shop):
    person = UserFactory(first_name="Pat", email="pat@example.com")
    BindingFactory(user=person, project=shop, role_name="operator")
    return person


@pytest.fixture
def changed(shop, owner):
    """The branch has something new, written by the owner."""
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    return shop


@pytest.fixture
def mails(monkeypatch, django_capture_on_commit_callbacks):
    """Every mail that a call sends, as its address, subject and text."""
    sent = []
    monkeypatch.setattr(mail, "mail_ready", lambda: True)
    monkeypatch.setattr(mail, "mail_allowed", lambda to: True)
    monkeypatch.setattr(mail, "mail_later", lambda write, **values: sent.append(values))

    def after(call, **values):
        sent.clear()
        with django_capture_on_commit_callbacks(execute=True):
            call(**values)
        return [(item["to"], item["subject"], item["text"]) for item in sent]

    return after


def head(shop) -> str:
    return repositories.commit_get(shop.folder, "work").id


def ask(shop, *people, actor, message=""):
    review_ask(project=shop, branch="work", reviewers=[person.id for person in people], message=message, actor=actor)


def kinds(user) -> list[tuple[str, str, str]]:
    return [(item.kind, item.person, item.text) for item in inbox_list(user=user)]


def test_whoever_is_asked_finds_it_in_the_inbox_and_in_a_mail(changed, owner, pat, mails):
    told = mails(lambda: ask(changed, pat, actor=owner, message="The new sum"))
    text = "Olga (owner@example.com) asks you to review the branch work of the project shop."
    assert told == [("pat@example.com", "A review is waiting for you in shop", text)]
    assert kinds(pat) == [("review", "Olga", "The new sum")]
    assert kinds(owner) == []
    branch_approve(project=changed, branch="work", commit=head(changed), comment="Fine", actor=pat)
    assert kinds(pat) == []
    [request] = branch_review_get(project=changed, branch="work", commit=head(changed)).requests
    assert (request.request.answer, request.current) == ("approved", True)


def test_changes_that_somebody_wants_come_back_to_whoever_asked(changed, owner, pat, mails):
    ask(changed, pat, actor=owner)
    branch_approve(project=changed, branch="work", commit=head(changed), comment="", actor=pat)
    values = {"project": changed, "branch": "work", "commit": head(changed), "actor": pat}
    with pytest.raises(ApplicationError, match="Say what has to change"):
        review_refuse(**values, comment="  ")
    told = mails(review_refuse, **values, comment="Take the average")
    assert [(to, subject) for to, subject, _ in told] == [("owner@example.com", "Your branch in shop needs changes")]
    # What Pat approved before does not count next to that.
    assert not BranchApproval.objects.exists()
    assert kinds(owner) == [("changes", "Pat", "Take the average")]
    # A new commit is an answer to it.
    edit(changed, owner, "MAX(amount)", "AVG(amount)")
    assert kinds(owner) == []
    [request] = branch_review_get(project=changed, branch="work", commit=head(changed)).requests
    assert not request.current
    ask(changed, pat, actor=owner)
    assert kinds(pat) == [("review", "Olga", "")]
    assert ReviewRequest.objects.count() == 1


def test_only_somebody_who_can_help_is_asked(changed, owner, pat):
    viewer, stranger = UserFactory(), UserFactory()
    BindingFactory(user=viewer, project=changed, role_name="viewer")
    for person in (viewer, stranger):
        with pytest.raises(ApplicationError, match="who may publish this project"):
            ask(changed, person, actor=owner)
    edit(changed, pat, "MAX(amount)", "MIN(amount)")
    with pytest.raises(ApplicationError, match="Pat has a commit on work"):
        ask(changed, pat, actor=owner)
    assert not ReviewRequest.objects.exists()


def test_a_branch_without_changes_needs_nobody(shop, owner, pat):
    with pytest.raises(ApplicationError, match="changes nothing"):
        ask(shop, pat, actor=owner)
    with pytest.raises(ApplicationError, match="Nobody has asked you"):
        review_refuse(project=shop, branch="work", commit=head(shop), comment="x", actor=pat)


def test_a_request_goes_away_with_its_branch(changed, owner, pat):
    ask(changed, pat, actor=owner)
    review_withdraw(project=changed, branch="work", reviewer=pat.id)
    assert kinds(pat) == []
    ask(changed, pat, actor=owner)
    branch_merge(project=changed, branch="work", commit=head(changed), actor=owner)
    assert not ReviewRequest.objects.exists()
    edit(changed, owner, "MAX(amount)", "MIN(amount)")
    ask(changed, pat, actor=owner)
    branch_delete(project=changed, name="work")
    assert not ReviewRequest.objects.exists()


def test_who_can_be_asked(shop, owner, pat):
    group, dev, viewer = Group.objects.create(name="ops"), UserFactory(first_name="Dev"), UserFactory(first_name="Vic")
    dev.groups.add(group)
    BindingFactory(group=group, project=shop, role_name="operator", environments="dev")
    BindingFactory(user=viewer, project=shop, role_name="viewer")
    BindingFactory(user=UserFactory(is_active=False), project=shop, role_name="admin")
    BindingFactory(user=UserFactory(first_name="Elsewhere"), project=None, role_name="project-creator")
    found = {item.user.label: (item.can_publish, item.can_see_runs) for item in colleague_list(project=shop, user=pat)}
    # A role on branches lets Dev publish, because that scope counts everywhere, but not see the runs of prod.
    assert found == {"Olga": (True, True), "Pat": (True, True), "Dev": (True, False), "Vic": (False, True)}


@pytest.mark.parametrize(("name", "said"), [("work", "the branch work"), ("evil.example/login", "a branch")])
def test_a_name_that_looks_like_a_page_is_not_in_a_mail(name, said):
    assert branch_name(name) == said
