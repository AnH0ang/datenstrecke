import json

import pytest
from django.conf import settings
from django.urls import reverse
from django_vite.core.asset_loader import DjangoViteConfig

from datenstrecke.frontend.vite import SameOriginClient


@pytest.mark.parametrize("path", ["/", "/sign-in", "/projects/churn/edit/features", "/apiary"])
def test_every_page_of_the_studio_is_the_same(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert 'src="/static/studio/src/app/main.tsx"' in response.text
    assert "no-store" in response["Cache-Control"]


@pytest.mark.parametrize("path", ["/api/v1/missing", "/accounts/signup/", "/static/studio/assets/gone.js"])
def test_what_is_missing_elsewhere_is_no_page(client, path):
    assert client.get(path).status_code == 404


def test_the_admin_opens_without_a_slash(client):
    assert client.get("/admin", follow=False)["Location"] == "/admin/"


def test_the_page_brings_the_token_for_the_first_post(client, db):
    assert settings.CSRF_COOKIE_NAME not in client.get(reverse("api:authentication:session-get")).cookies
    assert client.get("/sign-in").cookies[settings.CSRF_COOKIE_NAME].value


def test_the_page_says_where_errors_go_only_if_they_go_anywhere(client, settings):
    assert 'id="sentry"' not in client.get("/sign-in").text
    settings.SENTRY_STUDIO_DSN = "https://key@sentry.test/2"
    page = client.get("/sign-in").text
    assert '<script id="sentry" type="application/json">{"dsn": "https://key@sentry.test/2"' in page


def test_a_release_takes_the_names_from_the_manifest(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"src/app/main.tsx": {"file": "assets/main-1a2b.js", "css": ["assets/main-3c4d.css"]}})
    )
    studio = SameOriginClient(DjangoViteConfig(static_url_prefix="studio", manifest_path=manifest))
    tags = studio.generate_vite_asset("src/app/main.tsx")
    assert "/static/studio/assets/main-1a2b.js" in tags
    assert "/static/studio/assets/main-3c4d.css" in tags
