import os
import shutil
from datetime import timedelta

import pytest
from django.utils import timezone

from datenstrecke.integrations import environments
from datenstrecke.integrations.environments import environments_delete
from datenstrecke.integrations.runtime import environment_name, environment_open


@pytest.fixture
def root(settings, tmp_path, monkeypatch):
    settings.ENVIRONMENTS_DIR = tmp_path / "environments"
    settings.ENVIRONMENTS_DIR.mkdir()
    return settings.ENVIRONMENTS_DIR


@pytest.fixture
def cleaned(root, monkeypatch):
    """What uv is told to forget."""
    commands = []

    def ran(command, *_, **options):
        commands.append(command[3:])
        return 0, ""

    monkeypatch.setattr(environments, "process_wait", ran)
    return commands


def installed(root, name, *packages, days=30, ready=True):
    """An environment that was needed some days ago."""
    folder = root / name
    for package in packages:
        (folder / "lib/python3.14/site-packages" / f"{package}.dist-info").mkdir(parents=True)
    (folder / "bin").mkdir(parents=True)
    (folder / "bin/python").touch()
    then = (timezone.now() - timedelta(days=days)).timestamp()
    if ready:
        (folder / ".ready").touch()
        os.utime(folder / ".ready", (then, then))
    os.utime(folder, (then, then))
    return folder


def delete(*keep):
    return environments_delete(keep=set(keep), unused_since=timezone.now() - timedelta(days=7))


def test_only_what_nobody_needs_is_deleted(root, cleaned):
    old, branch, recent, broken = (f"{number}" * 16 for number in range(4))
    installed(root, old, "polars-1.0", "scikit_learn-1.8.0", "numpy-2.4.0")
    installed(root, branch, "polars-2.0", "numpy-2.4.0")
    installed(root, recent, "polars-2.0", days=1)
    installed(root, broken, ready=False)
    compiled = root / "bytecode" / str(root / old).lstrip("/")
    compiled.mkdir(parents=True)
    (root / "sessions").mkdir()
    assert sorted(delete(branch)) == [old, broken]
    assert {path.name for path in root.iterdir() if path.suffix != ".lock"} == {
        branch, recent, "bytecode", "sessions", ".trash",
    }  # fmt: skip
    assert not compiled.exists()
    # What another environment has in the same version stays in the cache of uv.
    assert cleaned == [["polars", "scikit_learn"]]
    assert delete(branch) == []
    assert len(cleaned) == 1


def test_an_environment_stays_as_long_as_a_process_uses_it(root, cleaned, tmp_path):
    checkout = tmp_path / "shop"
    checkout.mkdir()
    (checkout / "uv.lock").write_text("version = 1")
    folder = installed(root, environment_name(b"version = 1"))
    with environment_open(checkout) as python:
        assert python == folder / "bin/python"
        assert environments_delete(keep=set(), unused_since=timezone.now() + timedelta(days=1)) == []
    # It was needed just now, so it is not old.
    assert delete() == []
    assert environments_delete(keep=set(), unused_since=timezone.now() + timedelta(days=1)) == [folder.name]


def test_an_environment_that_goes_away_at_the_last_moment_is_installed_again(root, tmp_path, monkeypatch):
    checkout = tmp_path / "shop"
    checkout.mkdir()
    (checkout / "uv.lock").write_text("version = 1")
    folder, asked = installed(root, environment_name(b"version = 1")), []

    def ensure(checkout, beat, **_):
        asked.append(checkout)
        if len(asked) == 1:
            shutil.rmtree(folder)
        else:
            installed(root, folder.name)
        return folder / "bin/python"

    monkeypatch.setattr("datenstrecke.integrations.runtime.environment_ensure", ensure)
    with environment_open(checkout) as python:
        assert python.exists()
    assert len(asked) == 2
