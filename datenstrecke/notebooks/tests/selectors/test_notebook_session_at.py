import pytest

from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import notebook_session_at
from datenstrecke.notebooks.tests.factories import NotebookSessionFactory
from datenstrecke.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_only_the_owner_reaches_a_running_session():
    session = NotebookSessionFactory(address="worker:2718", status=NotebookSession.Status.RUNNING)
    for rest in ("", "/", "/api/status", "?file=x"):
        assert notebook_session_at(uri=f"/notebooks/{session.id}{rest}", user=session.owner) == session
    assert notebook_session_at(uri=session.url, user=UserFactory()) is None
    assert notebook_session_at(uri=f"/notebooks/{session.id}x", user=session.owner) is None


def test_a_session_needs_an_address():
    starting = NotebookSessionFactory()
    ended = NotebookSessionFactory(address="worker:2718", status=NotebookSession.Status.STOPPED)
    for session in (starting, ended):
        assert notebook_session_at(uri=session.url, user=session.owner) is None
