from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import COOKIE
from datenstrecke.projects.tests.factories import ProjectFactory
from datenstrecke.users.tests.factories import UserFactory

GATE = reverse("api:notebooks:gate-notebook")


@pytest.fixture(autouse=True)
def domain(settings):
    settings.NOTEBOOK_HOST = "acme-notebooks.test"


def running(owner):
    status = NotebookSession.Status.RUNNING
    return NotebookSession.objects.create(
        project=ProjectFactory(), environment="work", path="notebooks/a.py", owner=owner, status=status, address="w:1"
    )


@pytest.fixture
def session(owner):
    return running(owner)


def asked(uri, host, cookie=""):
    """What Caddy gets when a browser that has never seen the Studio asks for something."""
    client = APIClient()
    if cookie:
        client.cookies[COOKIE] = cookie
    return client.get(GATE, headers={"X-Forwarded-Uri": uri, "X-Forwarded-Host": host})


def opened(session, client_of):
    address = reverse("api:notebooks:notebook-session-open", args=[session.project.slug, session.id])
    url = client_of(session.owner).get(address, query_params={"env": "work"}).json()["url"]
    parts = urlsplit(url)
    return parts.hostname, f"{parts.path}?{parts.query}"


def test_a_ticket_becomes_a_cookie_for_one_session(session, client_of):
    host, uri = opened(session, client_of)
    assert host == f"{session.owner.id.hex}.acme-notebooks.test"
    answer = asked(f"{uri}&file=a.py", host)
    assert (answer.status_code, answer["Location"]) == (302, f"{session.url}?file=a.py")
    cookie = answer.cookies[COOKIE]
    assert (cookie["path"], cookie["secure"], cookie["httponly"], cookie["samesite"]) == (
        session.url,
        True,
        True,
        "None",
    )
    allowed = asked(f"{session.url}ws", host, cookie.value)
    assert (allowed.status_code, allowed["X-Upstream"], allowed["X-Studio"]) == (200, "w:1", "https://studio.test")


def test_nothing_else_opens_a_session(session, client_of, owner, monkeypatch):
    host, uri = opened(session, client_of)
    cookie = asked(uri, host).cookies[COOKIE].value
    other, neighbour = running(owner), running(UserFactory())
    assert asked(session.url, host).status_code == 403
    assert asked(other.url, host, cookie).status_code == 403
    assert asked(neighbour.url, neighbour.host, cookie).status_code == 403
    # Not at the address of the Studio, and not at the name of somebody else.
    assert asked(uri, "studio.test").status_code == 403
    assert asked(session.url, neighbour.host, cookie).status_code == 403
    signed_in = client_of(owner).get(GATE, headers={"X-Forwarded-Uri": session.url, "X-Forwarded-Host": "studio.test"})
    assert signed_in.status_code == 403
    # A ticket is no cookie, and it is old after a minute.
    assert asked(session.url, host, uri.partition("ticket=")[2]).status_code == 403
    later = (timezone.now() + timedelta(minutes=2)).timestamp()
    monkeypatch.setattr("django.core.signing.time.time", lambda: later)
    assert asked(uri, host).status_code == 403
    assert asked(session.url, host, cookie).status_code == 200


def test_an_account_that_is_closed_opens_nothing(session, client_of):
    host, uri = opened(session, client_of)
    cookie = asked(uri, host).cookies[COOKIE].value
    session.owner.is_active = False
    session.owner.save()
    assert asked(session.url, host, cookie).status_code == 403


def test_a_certificate_is_only_for_somebody_with_a_notebook(session):
    address = reverse("api:notebooks:gate-notebook-domain")

    def status(domain):
        return APIClient().get(address, {"domain": domain}).status_code

    assert status(session.host) == 200
    for domain in (f"{UserFactory().id.hex}.acme-notebooks.test", "www.acme-notebooks.test", "acme-notebooks.test"):
        assert status(domain) == 403
    assert status(f"{session.owner.id.hex}.evil.test") == 403
    NotebookSession.objects.update(status=NotebookSession.Status.STOPPED)
    assert status(session.host) == 403


def test_without_a_domain_the_address_of_the_studio_is_used(settings, session, client_of):
    settings.NOTEBOOK_HOST = ""
    address = reverse("api:notebooks:notebook-session-open", args=[session.project.slug, session.id])
    assert client_of(session.owner).get(address, query_params={"env": "work"}).json() == {"url": session.url}
    gate = client_of(session.owner).get(GATE, headers={"X-Forwarded-Uri": session.url})
    assert (gate.status_code, gate["X-Upstream"]) == (200, "w:1")
