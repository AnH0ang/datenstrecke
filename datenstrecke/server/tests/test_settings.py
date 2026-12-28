import pytest
from pydantic import ValidationError

from datenstrecke.server.settings import ServerSettings


@pytest.fixture
def clean(monkeypatch):
    for name in ("DATENSTRECKE_SECRET_KEY", "DATENSTRECKE_DEBUG", "DATENSTRECKE_SECURE_COOKIES"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_production_needs_a_secret(clean):
    with pytest.raises(ValidationError, match="Set DATENSTRECKE_SECRET_KEY"):
        ServerSettings()


def test_the_names_from_before_still_count(clean):
    clean.setenv("DJANGO_SECRET_KEY", "old")
    found = ServerSettings()
    assert (found.secret_key, found.secure_cookies, found.debug) == ("old", True, False)
    clean.setenv("DATENSTRECKE_SECRET_KEY", "new")
    assert ServerSettings().secret_key == "new"


def test_development_needs_nothing(clean):
    clean.setenv("DJANGO_DEBUG", "on")
    found = ServerSettings()
    assert (found.debug, found.secure_cookies, found.hosts) == (True, False, [])
    clean.setenv("DATENSTRECKE_HOST", ":80")
    assert ServerSettings().hosts == []


def test_lists_are_separated_by_commas(clean):
    clean.setenv("DATENSTRECKE_SECRET_KEY", "k")
    clean.setenv("DATENSTRECKE_LANGUAGE_MODEL_HOSTS", "ollama,vllm")
    clean.setenv("DATENSTRECKE_HOST", "ml.example.com")
    found = ServerSettings()
    assert (found.language_model_hosts, found.hosts) == (["ollama", "vllm"], ["ml.example.com", "localhost"])
