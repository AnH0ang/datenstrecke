"""What each kind of channel gets for the same message."""

import json

import httpx
import pytest

from datenstrecke.connections.channels import BaseChannelKind
from datenstrecke.connections.models import Channel
from datenstrecke.connections.services import channel_send, channel_set

LINK = "https://studio.example.com/projects/shop/runs/1?env=prod"
TEXT = "Run 1, started by trigger nightly\nsum_up: no column <kind> for @everyone"


@pytest.fixture
def posted(shop, monkeypatch):
    """The body that a channel posts."""

    def post(kind, text=TEXT, link=LINK):
        bodies = []

        def answer(url, json, **options):
            bodies.append(json)
            return httpx.Response(204, request=httpx.Request("POST", url))

        monkeypatch.setattr(httpx, "post", answer)
        channel = channel_set(project=shop, name="team", kind=kind, target="", url="https://hooks.example.com/T")
        assert channel_send(channel=channel, title="shop: a run failed", text=text, link=link, event={"event": "x"})
        return bodies[0]

    return post


def test_every_kind_has_a_class():
    assert set(BaseChannelKind.registry) == set(Channel.Kind.values)


def test_slack_gets_a_link_and_calls_nobody(posted):
    lines = posted("slack")["text"].split("\n")
    assert lines[0] == "*shop: a run failed*"
    assert lines[2] == "sum_up: no column &lt;kind&gt; for @everyone"
    assert lines[3] == f"<{LINK}|Open in datenstrecke>"


def test_teams_gets_an_adaptive_card(posted):
    [attachment] = posted("teams")["attachments"]
    card = attachment["content"]
    assert (attachment["contentType"], card["type"]) == ("application/vnd.microsoft.card.adaptive", "AdaptiveCard")
    assert card["body"][0]["text"] == "shop: a run failed"
    assert [block["inlines"][0]["text"] for block in card["body"][1:]] == TEXT.split("\n")
    assert card["actions"] == [{"type": "Action.OpenUrl", "title": "Open in datenstrecke", "url": LINK}]
    assert posted("teams", link="")["attachments"][0]["content"]["actions"] == []


def test_discord_gets_an_embed_and_calls_nobody(posted):
    body = posted("discord")
    [embed] = body["embeds"]
    assert (embed["title"], embed["url"]) == ("shop: a run failed", LINK)
    assert r"sum\_up: no column <kind\> for @everyone" in embed["description"]
    assert body["allowed_mentions"] == {"parse": []}
    assert "url" not in posted("discord", link="")["embeds"][0]


@pytest.mark.parametrize("text", ["€" * 50_000, "€\n" * 50_000])
def test_teams_takes_28_kb(posted, text):
    assert len(json.dumps(posted("teams", text=text), ensure_ascii=False).encode()) < 28_000


def test_discord_takes_4096_characters(posted):
    assert len(posted("discord", text="_" * 50_000)["embeds"][0]["description"]) <= 4_096


def test_a_program_gets_the_link_as_well(posted):
    assert posted("webhook") == {"title": "shop: a run failed", "text": TEXT, "link": LINK, "event": "x"}


def test_an_email_ends_with_the_link(shop, mailoutbox):
    channel = channel_set(project=shop, name="mail", kind="email", target="team@example.com", url="")
    assert channel_send(channel=channel, title="Hello", text="World", link=LINK, event={})
    assert mailoutbox[0].body == f"World\n\n{LINK}"
