import json
import threading
import time

import pytest
import requests
from django.utils import translation

from datenstrecke.integrations.checks import mail_check
from datenstrecke.integrations.mail import mail_later, mail_ready, mail_send

RESEND = "anymail.backends.resend.EmailBackend"


@pytest.fixture
def resend(settings, monkeypatch):
    """What the API of Resend is asked, and what it answers."""
    settings.MAILERS = {"default": {"BACKEND": RESEND, "OPTIONS": {"api_key": "re_secret"}}}
    asked, answer = [], requests.Response()
    answer.status_code, answer._content = 200, b'{"id": "1"}'

    def request(self, **values):
        asked.append(values)
        return answer

    monkeypatch.setattr(requests.Session, "request", request)
    return asked, answer


def test_a_provider_takes_a_mail_through_its_api(resend):
    [asked, _] = resend
    values = {"button": "Open it", "link": "https://studio.test/x#a.b", "note": "It works once."}
    assert mail_send(to="pat@example.com", subject="Hello", text="<b>Olga</b> says hello.", **values)
    [request] = asked
    assert (request["url"], request["headers"]["Authorization"]) == (
        "https://api.resend.com/emails",
        "Bearer re_secret",
    )
    sent = json.loads(request["data"])
    assert (sent["to"], sent["subject"]) == (["pat@example.com"], "Hello")
    assert sent["text"] == "<b>Olga</b> says hello.\n\nOpen it:\nhttps://studio.test/x#a.b\n\nIt works once."
    assert 'href="https://studio.test/x#a.b"' in sent["html"]
    # People choose their names themselves.
    assert "&lt;b&gt;Olga&lt;/b&gt;" in sent["html"]


def test_a_provider_that_refuses_raises_nothing(resend, caplog):
    _, answer = resend
    answer.status_code, answer._content = 403, b'{"message": "You cannot write to pat@example.com"}'
    assert not mail_send(to="pat@example.com", subject="Hello", text="")
    assert "You cannot write to" in caplog.text
    assert "pat@example.com" not in caplog.text


@pytest.mark.parametrize(
    ("mailer", "problem"),
    [
        ({"BACKEND": RESEND, "OPTIONS": {"api_key": "x"}}, ""),
        ({"BACKEND": RESEND}, "OPTIONS must define 'api_key'"),
        ({"BACKEND": "anymail.backends.recent.EmailBackend"}, "Could not find BACKEND"),
    ],
)
def test_a_wrong_provider_stops_the_start(settings, mailer, problem):
    settings.MAILERS = {"default": mailer}
    found = [error.msg for error in mail_check()]
    assert (problem in found[0]) if problem else found == []


def test_a_mail_to_somebody_else_does_not_mix_two_languages(mailoutbox):
    with translation.override("de"):
        assert mail_send(to="pat@example.com", subject="You have a role", text="", button="Open", link="https://x.test")
    page = mailoutbox[0].alternatives[0].content
    assert '<html lang="en">' in page
    assert "If the button does nothing" in page


def test_a_line_break_in_a_name_starts_no_header(mailoutbox):
    assert mail_send(to="pat@example.com", subject="Hello\nBcc: everybody@example.com", text="")
    assert mailoutbox[0].subject == "Hello Bcc: everybody@example.com"


def test_a_link_needs_a_mail_server_and_an_address(settings):
    assert mail_ready()
    settings.STUDIO_URL = ""
    assert not mail_ready()
    settings.STUDIO_URL, settings.MAILERS = "https://studio.test", {}
    assert not mail_ready()


def test_a_message_that_can_wait_does_not_hold_anybody_up():
    here, gone, sent = threading.current_thread(), threading.Event(), []

    def fail():
        raise RuntimeError("nobody hears this")

    def write(to):
        gone.wait(5)
        sent.append((to, threading.current_thread() is here))

    mail_later(fail)
    mail_later(write, to="pat@example.com")
    assert sent == []
    gone.set()
    deadline = time.monotonic() + 5
    while not sent and time.monotonic() < deadline:
        time.sleep(0.01)
    assert sent == [("pat@example.com", False)]
