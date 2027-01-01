import pytest

from datenstrecke.authentication.tests.utils import service_sign_in
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services.notebooks import notebook_create
from datenstrecke.notebooks.services.sessions import notebook_session_start, notebook_session_stop
from datenstrecke.notebooks.tests.factories import NotebookSessionFactory
from datenstrecke.users.models import User
from datenstrecke.users.tests.factories import UserFactory


@pytest.fixture
def start(shop, owner, django_capture_on_commit_callbacks):
    path = notebook_create(project=shop, branch="work", name="explore", dataset="", actor=owner)

    def call(actor=owner, **values):
        with django_capture_on_commit_callbacks(execute=True):
            return notebook_session_start(project=shop, environment="work", path=path, actor=actor, **values)

    return call


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(temporal, "workflow_start", lambda name, *args, **options: calls.append(options["id"]))
    return calls


def test_a_person_has_one_session_per_notebook(start, started):
    session = start()
    assert start() == session
    assert started == [f"notebook:{session.id}"]


def test_a_session_keeps_the_theme_it_was_started_with(start, started):
    session = start(theme="dark")
    session.refresh_from_db()
    assert session.theme == "dark"


def test_two_people_with_tokens_of_one_account_share_no_session(shop, owner, start, started):
    account = service_sign_in(shop, owner)
    first = start(account)
    assert (first.token_maker, start(account)) == (owner, first)
    other = User.objects.get(id=account.id)
    other.token_maker = UserFactory()
    assert start(other) != first


def test_a_session_that_cannot_start_does_not_block_the_next(start, started, monkeypatch):
    def offline(*args, **options):
        raise ApplicationError("The workflow service cannot be reached", code="temporal_offline")

    with monkeypatch.context() as broken:
        broken.setattr(temporal, "workflow_start", offline)
        with pytest.raises(ApplicationError, match="cannot be reached"):
            start()
    failed = NotebookSession.objects.get()
    assert (failed.status, failed.error) == ("failed", "The workflow service cannot be reached")
    assert failed.ended_at is not None
    session = start()
    assert (session != failed, session.status) == (True, "starting")


def test_only_a_running_session_can_be_stopped(db, monkeypatch):
    cancelled = []
    monkeypatch.setattr(temporal, "workflow_cancel", cancelled.append)
    session = NotebookSessionFactory(status=NotebookSession.Status.RUNNING)
    notebook_session_stop(session=session)
    assert cancelled == [f"notebook:{session.id}"]
    with pytest.raises(ApplicationError, match="already stopped"):
        notebook_session_stop(session=NotebookSessionFactory(status=NotebookSession.Status.STOPPED))
