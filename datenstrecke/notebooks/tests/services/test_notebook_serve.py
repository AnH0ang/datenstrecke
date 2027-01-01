import sys
from contextlib import nullcontext
from pathlib import Path

import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.services import notebooks, serving, sessions
from datenstrecke.notebooks.tests.factories import NotebookSessionFactory


@pytest.fixture
def rooms(monkeypatch):
    """Where the process of each session would live. None of them starts."""
    found = []

    def process_open(command, *, room, **options):
        found.append(room)
        raise ApplicationError("It does not start")

    monkeypatch.setattr(serving, "process_open", process_open)
    monkeypatch.setattr(serving, "gateway_open", lambda *args, **options: nullcontext("http://localhost"))
    monkeypatch.setattr(serving, "environment_open", lambda *args, **options: nullcontext(Path(sys.executable)))
    return found


def test_the_time_limit_of_a_step_ends_no_session(shop, owner, settings, rooms):
    settings.LIMITS = {"step_minutes": "60", "memory_gb": "1"}
    path = notebooks.notebook_create(project=shop, branch="work", name="explore", dataset="", actor=owner)
    session = NotebookSessionFactory(project=shop, owner=owner, path=path)
    assert serving.notebook_serve(session_id=str(session.id), beat=lambda: None) == "stopped"
    [room] = rooms
    assert (room.limits.seconds, room.limits.memory) == (0, 1024**3)


def test_a_session_whose_worker_is_lost_is_over(db):
    session = NotebookSessionFactory(status=NotebookSession.Status.RUNNING)
    sessions.notebook_session_fail(session_id=str(session.id), error="The worker did not finish")
    session.refresh_from_db()
    assert (session.status, session.error) == ("failed", "The worker did not finish")
    # One that has ended just before keeps what it says.
    sessions.notebook_session_fail(session_id=str(session.id), error="Too late")
    session.refresh_from_db()
    assert session.error == "The worker did not finish"
