import pytest
from django.conf import settings as configured
from django.test import RequestFactory

from datenstrecke.api.throttling import ClientThrottle


def seen(header=None):
    headers = {"X-Forwarded-For": header} if header else {}
    return ClientThrottle().get_ident(RequestFactory(headers=headers).get("/"))


@pytest.mark.parametrize(
    ("header", "client"),
    [
        # What the proxy of the stack sends for a client that it does not trust, whatever that client has written.
        ("203.0.113.7", "203.0.113.7"),
        # Behind an ingress that replaces the header, for a client on the internet and one in the same network.
        ("203.0.113.7, 10.0.0.1", "203.0.113.7"),
        ("10.8.0.5, 10.0.0.1", "10.8.0.5"),
        # Behind one that adds to it. The first address is made up.
        ("192.0.2.1, 203.0.113.7, 10.0.0.1", "203.0.113.7"),
        ("192.0.2.1, 10.8.0.5, 10.0.0.1", "10.8.0.5"),
        # No proxy at all, as in development.
        (None, "127.0.0.1"),
    ],
)
def test_a_limit_counts_the_client_and_not_what_it_says(header, client):
    assert seen(header) == client


def test_one_more_proxy_in_front_is_one_more_hop(settings):
    settings.REST_FRAMEWORK = {**configured.REST_FRAMEWORK, "NUM_PROXIES": 3}
    assert seen("192.0.2.1, 203.0.113.7, 198.51.100.1, 10.0.0.1") == "203.0.113.7"


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", True),
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("203.0.113.7", "203.0.113.8", False),
        ("::ffff:203.0.113.7", "::ffff:203.0.113.8", False),
        ("203.0.113.7:4711", "203.0.113.7:4712", True),
        ("[2001:db8:1:2::1]:4711", "[2001:db8:1:2::2]:4712", True),
    ],
)
def test_one_client_counts_as_one(one, other, same):
    assert (seen(one) == seen(other)) == same
