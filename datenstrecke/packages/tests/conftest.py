"""A package index in a folder, so that uv works for real and without the network."""

import zipfile

import pytest

from datenstrecke.integrations import temporal
from datenstrecke.packages.services.execution import package_change_execute
from datenstrecke.projects import repositories
from datenstrecke.projects.tests.utils import folder_of

MANIFEST = """\
[project]
name = "shop"
version = "0"
requires-python = ">=3.12"
# What the steps import.
dependencies = [
    "base",  # stays
]

[tool.uv]
package = false
no-index = true
find-links = ["{index}"]
"""


@pytest.fixture
def index(tmp_path):
    folder = tmp_path / "index"
    folder.mkdir()

    def publish(name, version, *needs, tag="py3-none-any"):
        about = f"{name}-{version}.dist-info"
        with zipfile.ZipFile(folder / f"{name}-{version}-{tag}.whl", "w") as wheel:
            wheel.writestr(f"{name}.py", f"version = '{version}'\n")
            lines = [f"Requires-Dist: {need}\n" for need in needs]
            wheel.writestr(
                f"{about}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n{''.join(lines)}"
            )
            wheel.writestr(f"{about}/WHEEL", f"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: {tag}\n")
            wheel.writestr(f"{about}/RECORD", "")

    publish("base", "1.0")
    publish("tiny", "1.0")
    publish("tiny", "2.0", "helper")
    publish("helper", "1.0")
    publish("old", "1.0", "base<1")
    publish("foreign", "1.0", tag="cp39-cp39-win32")
    return folder


@pytest.fixture
def packed(shop, index, settings, tmp_path):
    """The shop with the dependencies of a tiny index, not locked yet."""
    settings.ENVIRONMENTS_DIR = tmp_path / "environments"
    files = {"pyproject.toml": MANIFEST.format(index=index), "uv.lock": None}
    repositories.commit_write(folder_of("shop"), "work", files, "Use the index", "Olga", "owner@example.com")
    return shop


@pytest.fixture
def worker(monkeypatch):
    """A worker that waits. Calling it does everything that was started, and says how it ended."""
    waiting = []
    monkeypatch.setattr(temporal, "pool_workers", lambda pool: [{"identity": "test", "seen_at": ""}])
    monkeypatch.setattr(temporal, "workflow_start", lambda name, change, **options: waiting.append(change))
    return lambda: [package_change_execute(change_id=waiting.pop(0), beat=lambda: None) for _ in list(waiting)]


@pytest.fixture
def change(packed, owner, worker, django_capture_on_commit_callbacks):
    """Start a change and let the worker do it."""

    def call(service, actor=owner, **values):
        with django_capture_on_commit_callbacks(execute=True):
            started = service(project=packed, branch="work", actor=actor, **values)
        worker()
        started.refresh_from_db()
        return started

    return call
