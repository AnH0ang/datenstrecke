import pytest

from datenstrecke.connections.services.channels import channel_set
from datenstrecke.core.exceptions import ApplicationError


def test_the_address_of_a_webhook_is_a_secret(shop):
    channel = channel_set(
        project=shop, name="ml-alerts", kind="slack", target="", url="https://hooks.example.com/T/secret"
    )
    assert channel.target == "hooks.example.com"
    assert channel_set(project=shop, name="ml-alerts", kind="slack", target="", url="").secrets == channel.secrets


def test_an_email_address_is_no_secret(shop):
    channel = channel_set(project=shop, name="team", kind="email", target="team@example.com", url="")
    assert (channel.target, channel.secrets) == ("team@example.com", {})


@pytest.mark.parametrize(
    "values", [{"kind": "email", "target": "team", "url": ""}, {"kind": "slack", "target": "", "url": "hooks.test"}]
)
def test_a_channel_needs_an_address(shop, values):
    with pytest.raises(ApplicationError):
        channel_set(project=shop, name="team", **values)
