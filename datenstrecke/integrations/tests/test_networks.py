import socket
from ipaddress import ip_address, ip_network

import pytest

from datenstrecke.integrations import networks
from datenstrecke.integrations.networks import address_allowed, networks_closed


@pytest.fixture(autouse=True)
def services(settings, monkeypatch):
    """The database, Temporal and MLflow, each with an address of its own."""
    known = {"postgres": "172.18.0.2", "temporal": "172.18.0.3", "mlflow": "203.0.113.9"}
    settings.DATABASES, settings.REACHABLE_NETWORKS = {"default": {"HOST": "postgres"}}, []
    settings.TEMPORAL_ADDRESS, settings.MLFLOW_TRACKING_URI = "temporal:7233", "http://mlflow:5000/mlflow"

    def found(host, *_, **options):
        if host not in known:
            raise socket.gaierror
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (known[host], 0))]

    monkeypatch.setattr(networks.socket, "getaddrinfo", found)
    return known


@pytest.mark.parametrize(
    ("address", "private", "allowed"),
    [
        ("93.184.215.14", False, True),
        ("2606:2800:21f::1", False, True),
        # The network of a company, which is open unless the operator closes it.
        ("10.0.0.5", True, True),
        ("10.0.0.5", False, False),
        ("192.168.1.10", False, False),
        ("100.64.0.1", False, False),
        ("fd00::1", False, False),
        # This machine, the metadata of a cloud, and the services of the installation are always closed.
        ("127.0.0.1", True, False),
        ("169.254.169.254", True, False),
        ("::1", True, False),
        ("::ffff:127.0.0.1", True, False),
        ("::ffff:10.0.0.5", False, False),
        ("0.0.0.0", True, False),
        ("172.18.0.2", True, False),
        ("203.0.113.9", True, False),
        ("224.0.0.1", True, False),
    ],
)
def test_which_addresses_are_open(settings, address, private, allowed):
    settings.ALLOW_PRIVATE_NETWORKS = private
    assert address_allowed(ip_address(address)) == allowed


def test_the_operator_opens_a_network(settings):
    settings.ALLOW_PRIVATE_NETWORKS = False
    settings.REACHABLE_NETWORKS = ["10.1.2.0/24", "169.254.169.254"]
    allowed = [address_allowed(ip_address(text)) for text in ("10.1.2.9", "10.1.3.9", "169.254.169.254")]
    assert allowed == [True, False, True]


def test_a_service_that_has_no_address_closes_nothing(settings, services):
    services.clear()
    settings.ALLOW_PRIVATE_NETWORKS = True
    assert ip_network("172.18.0.2/32") not in networks_closed()
