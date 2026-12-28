import json

import pytest

from datenstrecke.server.domain.web.vite import page_make
from datenstrecke.server.tests.client import got

ORIGIN = "http://testserver"


@pytest.mark.parametrize("path", ["/", "/sign-in", "/projects/churn/edit/features", "/apiary"])
async def test_every_page_of_the_studio_is_the_same(browser, path):
    response = await browser().get(f"{ORIGIN}{path}")
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "text/html; charset=utf-8"
    assert "no-store" in response.headers["Cache-Control"]
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"


@pytest.mark.parametrize(
    "path", ["/api/v1/missing", "/accounts/signup/", "/static/studio/assets/gone.js", "/admin", "/admin/"]
)
async def test_what_is_missing_elsewhere_is_no_page(browser, path):
    assert (await browser().get(f"{ORIGIN}{path}")).status_code == 404


async def test_the_page_brings_the_token_for_the_first_post(browser):
    client = browser()
    client.cookies.clear()
    await got(client, "/session")
    assert "csrftoken" not in client.cookies
    await client.get(f"{ORIGIN}/sign-in")
    assert client.cookies["csrftoken"]


def test_development_takes_the_files_from_vite(tmp_path):
    page = page_make(tmp_path, live=True).decode()
    assert 'src="/static/studio/src/app/main.tsx"' in page
    assert '"/static/studio/@react-refresh"' in page


def test_a_release_takes_the_names_from_the_manifest(tmp_path):
    chunks = {
        "src/app/main.tsx": {"file": "assets/main-1a2b.js", "css": ["assets/main-3c4d.css"], "imports": ["_ui.js"]},
        "_ui.js": {"file": "assets/ui-5e6f.js", "css": ["assets/ui-7a8b.css"], "imports": ["src/app/main.tsx"]},
    }
    (tmp_path / "manifest.json").write_text(json.dumps(chunks))
    page = page_make(tmp_path, live=False).decode()
    assert '<script type="module" crossorigin src="/static/studio/assets/main-1a2b.js"></script>' in page
    assert '<link rel="modulepreload" crossorigin href="/static/studio/assets/ui-5e6f.js" />' in page
    for style in ("main-3c4d", "ui-7a8b"):
        assert f'<link rel="stylesheet" href="/static/studio/assets/{style}.css" />' in page
