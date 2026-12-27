import httpx

from datenstrecke.connections.services import channel_send, channel_set


def test_an_error_of_a_webhook_does_not_show_its_address(shop, monkeypatch):
    channel = channel_set(
        project=shop, name="hook", kind="webhook", target="", url="https://hooks.example.com/T/secret"
    )
    monkeypatch.setattr(httpx, "post", lambda url, **_: httpx.Response(500, request=httpx.Request("POST", url)))
    assert not channel_send(channel=channel, title="", text="", event={})
    assert channel.send_error == "The channel answered 500 Internal Server Error"
