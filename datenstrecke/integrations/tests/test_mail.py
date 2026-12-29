import threading
import time

from datenstrecke.integrations.mail import mail_later, mail_ready, mail_send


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
