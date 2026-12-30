from datetime import timedelta

import httpx
import pytest
from django.utils import timezone

from datenstrecke.integrations import temporal
from datenstrecke.releases import selectors
from datenstrecke.releases.models import Release
from datenstrecke.releases.selectors import release_newer
from datenstrecke.releases.services import release_check, release_schedule

pytestmark = pytest.mark.django_db


@pytest.fixture
def github(monkeypatch):
    """What GitHub answers. It keeps the requests."""
    monkeypatch.setattr(selectors, "version", lambda name: "0.9.0")
    requests = []

    def answer(tag="v0.10.0", status=200, error=None):
        def get(url, **options):
            requests.append((url, options))
            if error:
                raise error
            return httpx.Response(status, json={"tag_name": tag}, request=httpx.Request("GET", url))

        monkeypatch.setattr(httpx, "get", get)
        return requests

    return answer


def yesterday():
    Release.objects.update(updated_at=timezone.now() - timedelta(days=1))


def test_a_newer_release_is_found(github):
    requests = github()
    release_check()
    newer = release_newer()
    assert (newer.version, newer.notes) == (
        "0.10.0",
        "https://github.com/AnH0ang/datenstrecke/releases/tag/v0.10.0",
    )
    assert requests == [
        (
            "https://api.github.com/repos/AnH0ang/datenstrecke/releases/latest",
            {"headers": {"User-Agent": "datenstrecke"}, "timeout": 10},
        )
    ]


def test_the_guide_fits_the_installation(monkeypatch):
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    assert Release().guide.endswith("/self-hosting/docker-compose/#update")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert Release().guide.endswith("/self-hosting/kubernetes/#update")


@pytest.mark.parametrize("tag", ["v0.9.0", "v0.8.12"])
def test_the_same_or_an_older_one_is_no_news(github, tag):
    github(tag)
    release_check()
    assert Release.objects.exists()
    assert release_newer() is None


def test_it_asks_once_a_day(github):
    requests = github()
    release_check()
    release_check()
    assert len(requests) == 1
    yesterday()
    github("v0.11.0")
    release_check()
    assert (len(requests), release_newer().version, Release.objects.count()) == (2, "0.11.0", 1)


def test_an_answer_that_makes_no_sense_changes_nothing(github):
    github()
    release_check()
    for problem in ({"error": httpx.ConnectError("no network")}, {"status": 403}, {"tag": "nightly"}, {"tag": None}):
        yesterday()
        github(**problem)
        release_check()
        assert release_newer().version == "0.10.0"


def test_the_setting_turns_it_off(github, settings, monkeypatch):
    requests = github()
    release_check()
    schedules = {"release": None}
    monkeypatch.setattr(temporal, "schedule_set", lambda id, **values: schedules.update({id: values}))
    monkeypatch.setattr(temporal, "schedule_delete", lambda id: schedules.pop(id))
    release_schedule()
    minute, hour, *days = schedules["release"]["cron"].split()
    assert (int(minute) < 60, int(hour) < 24, days) == (True, True, ["*", "*", "*"])

    settings.DATENSTRECKE_RELEASE_CHECK = False
    release_schedule()
    yesterday()
    release_check()
    assert (schedules, len(requests), release_newer()) == ({}, 1, None)
