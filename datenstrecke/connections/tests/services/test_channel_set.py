from datenstrecke.connections.services import channel_set


def test_the_address_of_a_webhook_is_a_secret(shop):
    channel = channel_set(
        project=shop, name="ml-alerts", kind="slack", target="", url="https://hooks.example.com/T/secret"
    )
    assert channel.target == "hooks.example.com"
    assert channel_set(project=shop, name="ml-alerts", kind="slack", target="", url="").secrets == channel.secrets
