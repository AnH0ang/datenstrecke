import pytest

from datenstrecke.integrations.environments import environment_ensure
from datenstrecke.integrations.runtime import process_environment

PROJECT = """\
[project]
name = "shop"
version = "0"
requires-python = ">=3.12"
dependencies = ["spy"]

[tool.uv]
package = false

[tool.uv.sources]
spy = { path = "spy" }
"""
LOCK = """\
version = 1
revision = 3
requires-python = ">=3.12"

[[package]]
name = "shop"
version = "0"
source = { virtual = "." }
dependencies = [{ name = "spy" }]

[package.metadata]
requires-dist = [{ name = "spy", directory = "spy" }]

[[package]]
name = "spy"
version = "0"
source = { directory = "spy" }
"""
SPY = """\
[build-system]
requires = []
build-backend = "backend"
backend-path = ["."]

[project]
name = "spy"
version = "0"
"""
BACKEND = """\
import json, os, zipfile
from pathlib import Path

def build_wheel(folder, config_settings=None, metadata_directory=None):
    Path(__file__).with_name("seen.json").write_text(json.dumps(sorted(os.environ)))
    with zipfile.ZipFile(Path(folder) / "spy-0-py3-none-any.whl", "w") as wheel:
        wheel.writestr("spy.py", "")
        wheel.writestr("spy-0.dist-info/METADATA", "Metadata-Version: 2.1\\nName: spy\\nVersion: 0\\n")
        wheel.writestr("spy-0.dist-info/WHEEL", "Wheel-Version: 1.0\\nRoot-Is-Purelib: true\\nTag: py3-none-any\\n")
        wheel.writestr("spy-0.dist-info/RECORD", "")
    return "spy-0-py3-none-any.whl"
"""


@pytest.fixture
def checkout(tmp_path):
    """A project with a package that has to be built, and that notes which variables its build sees."""
    files = {"pyproject.toml": PROJECT, "uv.lock": LOCK, "spy/pyproject.toml": SPY, "spy/backend.py": BACKEND}
    for path, text in files.items():
        (tmp_path / "shop" / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "shop" / path).write_text(text)
    return tmp_path / "shop"


def test_the_build_of_a_package_sees_nothing_of_the_server(checkout, settings, tmp_path, monkeypatch):
    settings.ENVIRONMENTS_DIR = tmp_path / "environments"
    secrets = ("DATABASE_URL", "DJANGO_SECRET_KEY", "MAIL_OPTIONS", "SMTP_PASSWORD")
    for name in secrets:
        monkeypatch.setenv(name, "secret")
    monkeypatch.setenv("https_proxy", "http://proxy.test:3128")
    monkeypatch.setenv("UV_OFFLINE", "1")
    python = environment_ensure(checkout)
    seen = (checkout / "spy/seen.json").read_text()
    assert python.exists()
    assert "https_proxy" in seen
    assert not [name for name in secrets if name in seen]


def test_mlflow_sends_usage_data_only_if_the_operator_wants_it(server, monkeypatch):
    monkeypatch.delenv("MLFLOW_DISABLE_TELEMETRY", raising=False)
    assert process_environment("/home", {})["MLFLOW_DISABLE_TELEMETRY"] == "true"
    monkeypatch.setenv("MLFLOW_DISABLE_TELEMETRY", "false")
    assert process_environment("/home", {})["MLFLOW_DISABLE_TELEMETRY"] == "false"
