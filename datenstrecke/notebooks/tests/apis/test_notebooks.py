import pytest
from django.urls import reverse

from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.tests.factories import NotebookSessionFactory
from datenstrecke.users.tests.factories import UserFactory


def test_notebooks_are_listed_with_running_sessions(shop, owner, client_of):
    client = client_of(owner)
    body = {"branch": "work", "name": "explore"}
    made = client.post(reverse("api:notebooks:notebook-create", args=["shop"]), body, format="json")
    assert made.json() == {"path": "notebooks/explore.py"}
    session = NotebookSessionFactory(project=shop, owner=owner)
    NotebookSessionFactory(project=shop, owner=owner, status=NotebookSession.Status.STOPPED)
    found = client.get(reverse("api:notebooks:notebook-list", args=["shop"], query={"env": "work"})).json()
    assert [item["path"] for item in found["notebooks"]] == ["notebooks/explore.py"]
    assert [item["id"] for item in found["sessions"]] == [str(session.id)]


def test_a_session_belongs_to_its_owner(shop, owner, client_of):
    session = NotebookSessionFactory(project=shop, owner=UserFactory())
    address = reverse("api:notebooks:notebook-session-get", args=["shop", session.id], query={"env": "work"})
    assert client_of(owner).get(address).status_code == 404


def test_the_gate_names_the_worker(owner, client_of):
    session = NotebookSessionFactory(owner=owner, address="worker:2718", status=NotebookSession.Status.RUNNING)
    gate = reverse("api:notebooks:gate-notebook")
    opened = client_of(owner).get(gate, headers={"X-Forwarded-Uri": session.url})
    assert (opened.json(), opened.headers["X-Upstream"]) == ({"allowed": True}, "worker:2718")
    assert client_of(UserFactory()).get(gate, headers={"X-Forwarded-Uri": session.url}).status_code == 403


@pytest.mark.parametrize(
    ("origin", "status"),
    [
        ("https://studio.example.com:8443", 200),
        ("http://studio.example.com:8443", 403),
        ("https://studio.example.com", 403),
        ("https://other.example.com:8443", 403),
        ("null", 403),
    ],
)
def test_the_gate_opens_only_for_the_studio(owner, client_of, settings, origin, status):
    settings.ALLOWED_HOSTS = ["studio.example.com"]
    session = NotebookSessionFactory(owner=owner, address="worker:2718", status=NotebookSession.Status.RUNNING)
    headers = {
        "X-Forwarded-Uri": session.url,
        "X-Forwarded-Proto": "https",
        "Host": "studio.example.com:8443",
        "Origin": origin,
    }
    assert client_of(owner).get(reverse("api:notebooks:gate-notebook"), headers=headers).status_code == status
