import httpx
import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from datenstrecke.integrations import captcha


@pytest.fixture(autouse=True)
def nobody_has_tried():
    """The limits on tries count in the cache of the process, which other tests use as well."""
    cache.clear()


@pytest.fixture
def cloudflare(settings, monkeypatch):
    """Cloudflare knows one good answer, which counts once."""
    settings.TURNSTILE_SITE_KEY, settings.TURNSTILE_SECRET_KEY = "site", "secret"
    good, asked = {"yes"}, []

    def post(url, data, timeout):
        asked.append(data)
        fine = data["response"] in good
        good.discard(data["response"])
        return httpx.Response(200, json={"success": fine, "error-codes": [] if fine else ["invalid-input-response"]})

    monkeypatch.setattr(captcha.httpx, "post", post)
    return asked


@pytest.mark.parametrize("operation", ["sign-up-begin", "password-forget"])
def test_a_mail_goes_out_only_for_a_person(db, cloudflare, operation, monkeypatch):
    begun = []
    for name in ("sign_ups.sign_up_begin", "passwords.password_forget"):
        monkeypatch.setattr(f"datenstrecke.authentication.apis.{name}", lambda **values: begun.append(values))
    client, address = APIClient(), reverse(f"api:authentication:{operation}")

    def answers(**values):
        return client.post(address, {"email": "pat@example.com", **values}, format="json")

    assert answers().json()["errors"][0]["code"] == "captcha"
    assert answers(captcha="no").status_code == 400
    assert begun == []
    assert answers(captcha="yes").status_code == 200
    assert answers(captcha="yes").status_code == 400
    assert begun == [{"email": "pat@example.com"}]
    assert cloudflare[-1] == {"secret": "secret", "response": "yes"}


def test_nobody_gets_through_while_cloudflare_is_away(db, cloudflare, monkeypatch):
    def away(*args, **options):
        raise httpx.ConnectError("away")

    monkeypatch.setattr(captcha.httpx, "post", away)
    address = reverse("api:authentication:sign-up-begin")
    refused = APIClient().post(address, {"email": "pat@example.com", "captcha": "yes"}, format="json")
    assert refused.json()["errors"][0]["code"] == "captcha_offline"


def test_the_studio_learns_the_key_only_if_there_are_both(db, settings, cloudflare):
    address = reverse("api:authentication:session-get")
    assert APIClient().get(address).json()["captcha_site_key"] == "site"
    settings.TURNSTILE_SECRET_KEY = ""
    assert APIClient().get(address).json()["captcha_site_key"] == ""
