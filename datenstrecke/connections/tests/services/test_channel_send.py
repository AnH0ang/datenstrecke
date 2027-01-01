import httpx
from django.core.mail.backends.locmem import EmailBackend

from datenstrecke.connections.services.channels import channel_send, channel_set


def test_an_error_of_a_webhook_does_not_show_its_address(shop, monkeypatch):
    channel = channel_set(
        project=shop, name="hook", kind="webhook", target="", url="https://hooks.example.com/T/secret"
    )
    monkeypatch.setattr(httpx, "post", lambda url, **_: httpx.Response(500, request=httpx.Request("POST", url)))
    assert not channel_send(channel=channel, title="", text="", event={})
    assert channel.send_error == "The channel answered 500 Internal Server Error"


def test_a_message_that_arrives_clears_the_error(shop, monkeypatch):
    channel = channel_set(project=shop, name="hook", kind="webhook", target="", url="https://hooks.example.com/T")
    channel.send_error = "The channel answered 500"
    channel.save()
    sent = []

    def post(url, json, **options):
        sent.append((url, json))
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    assert channel_send(channel=channel, title="Hello", text="World", event={"event": "test"})
    channel.refresh_from_db()
    assert (channel.send_error, channel.sent_at is not None) == ("", True)
    assert sent == [("https://hooks.example.com/T", {"title": "Hello", "text": "World", "link": "", "event": "test"})]


def test_an_email_is_sent(shop, mailoutbox):
    channel = channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    assert channel_send(channel=channel, title="Hello", text="World", event={})
    assert (mailoutbox[0].subject, mailoutbox[0].to) == ("Hello", ["team@example.com"])


def test_an_address_that_no_mail_can_go_to_is_recorded(shop, monkeypatch):
    def refuse(self, messages):
        raise ValueError("Invalid address 'team@:80'")

    monkeypatch.setattr(EmailBackend, "send_messages", refuse)
    channel = channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    assert not channel_send(channel=channel, title="Hello", text="World", event={})
    assert channel.send_error == "Invalid address 'team@:80'"


def test_without_a_mail_server_the_channel_says_so(shop, settings):
    settings.MAILERS = {}
    channel = channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    assert not channel_send(channel=channel, title="Hello", text="World", event={})
    assert channel.send_error == "No mail server is set up. An administrator can set MAIL_PROVIDER or SMTP_HOST"
