import json

import httpx
import pytest

from datenstrecke.server.domain.connections.schemas import ChannelInput
from datenstrecke.server.domain.connections.services import channels as module
from datenstrecke.server.domain.connections.services.channels import ChannelService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted

HOOK = "https://hooks.example.com/T/secret"


@pytest.fixture
async def project(make):
    return await make.project(slug="shop")


@pytest.fixture
def channels(db_session):
    return ChannelService(db_session)


@pytest.fixture
def web(monkeypatch):
    """What webhooks get. They answer with the status that is set."""
    sent, state = [], {"status": 200}

    def respond(request):
        sent.append((str(request.url), json.loads(request.content)))
        return httpx.Response(state["status"])

    monkeypatch.setattr(module, "http_open", lambda: httpx.AsyncClient(transport=httpx.MockTransport(respond)))
    return sent, state


async def test_the_address_of_a_webhook_is_a_secret(project, channels):
    channel = await channels.define(project, "ml-alerts", ChannelInput("slack", url=HOOK))
    assert (channel.target, channel.secrets) == ("hooks.example.com", {"url": HOOK})
    # It stays when it is left out.
    assert (await channels.define(project, "ml-alerts", ChannelInput("slack"))).secrets == {"url": HOOK}


async def test_an_email_address_is_no_secret(project, channels):
    channel = await channels.define(project, "team", ChannelInput("email", target="team@example.com"))
    assert (channel.target, channel.secrets) == ("team@example.com", {})


@pytest.mark.parametrize("data", [ChannelInput("email", target="team"), ChannelInput("slack", url="hooks.test")])
async def test_a_channel_needs_an_address(project, channels, data):
    with pytest.raises(ApplicationError):
        await channels.define(project, "team", data)


@pytest.fixture
def mailbox(monkeypatch, settings):
    """A mail server that keeps what it gets, with everything that was asked of it before."""
    settings.mail.host, settings.mail.port, settings.mail.sender = "smtp.example.com", 587, "ds@example.com"
    settings.mail.user, settings.mail.password = "ds", "secret"
    calls = []

    class Server:
        def __init__(self, host, port, **options):
            calls.append(f"{type(self).__name__} {host}:{port}")

        def __enter__(self):
            return self

        def __exit__(self, *error):
            return None

        def starttls(self, **options):
            calls.append("starttls")

        def login(self, user, password):
            calls.append(f"login {user} {password}")

        def send_message(self, message):
            calls.append((message["From"], message["To"], message["Subject"], message.get_content()))

    monkeypatch.setattr(module.smtplib, "SMTP", type("Plain", (Server,), {}))
    monkeypatch.setattr(module.smtplib, "SMTP_SSL", type("Encrypted", (Server,), {}))
    return calls


@pytest.mark.parametrize(
    ("security", "steps"),
    [
        ("starttls", ["Plain smtp.example.com:587", "starttls", "login ds secret"]),
        ("tls", ["Encrypted smtp.example.com:587", "login ds secret"]),
        ("none", ["Plain smtp.example.com:587", "login ds secret"]),
    ],
)
async def test_an_email_is_sent(project, channels, mailbox, settings, security, steps):
    settings.mail.security = security
    channel = await channels.define(project, "team", ChannelInput("email", target="team@example.com"))
    assert await channels.send(channel, title="Hello", text="World", event={})
    assert mailbox == [*steps, ("ds@example.com", "team@example.com", "Hello", "World\n")]


async def test_without_a_mail_server_the_channel_says_so(project, channels, settings):
    settings.mail.host = ""
    channel = await channels.define(project, "team", ChannelInput("email", target="team@example.com"))
    assert not await channels.send(channel, title="Hello", text="World", event={})
    assert channel.send_error == "No mail server is set up. An administrator can set SMTP_HOST"


async def test_an_error_of_a_webhook_does_not_show_its_address(project, channels, web):
    _, state = web
    state["status"] = 500
    channel = await channels.define(project, "hook", ChannelInput("webhook", url=HOOK))
    assert not await channels.send(channel, title="", text="", event={})
    assert channel.send_error == "The channel answered 500 Internal Server Error"
    state["status"] = 200
    assert await channels.send(channel, title="Hello", text="World", event={"event": "test"})
    assert (channel.send_error, channel.sent_at is not None) == ("", True)
    assert web[0][-1] == (HOOK, {"title": "Hello", "text": "World", "event": "test"})


async def test_slack_has_a_format_of_its_own(project, channels, web):
    channel = await channels.define(project, "hook", ChannelInput("slack", url=HOOK))
    await channels.send(channel, title="Hello", text="World", event={"event": "test"})
    assert web[0] == [(HOOK, {"text": "*Hello*\nWorld"})]


async def test_a_channel_is_set_tried_and_deleted(project, owner, client_of, web):
    client, address = await client_of(owner), "/projects/shop/channels"
    assert (await posted(client, f"{address}/team", kind="webhook", url=HOOK))["target"] == "hooks.example.com"
    assert (await posted(client, f"{address}/team/test"))["send_error"] == ""
    assert web[0][0][1]["text"] == "Olga sent a test message from datenstrecke"
    assert [item["name"] for item in (await got(client, address))["channels"]] == ["team"]
    await posted(client, f"{address}/team/delete")
    assert await got(client, address) == {"channels": []}
