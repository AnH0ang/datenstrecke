"""The example in the documentation, installed and used as its page says."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).parents[3]
PAGE = REPOSITORY / "apps/docs/content/docs/build/plugins.md"
RUN = "from datenstrecke.cli.main import main; main()"
DESCRIBE = """
import json
from datenstrecke.connections.types import BaseConnection
from datenstrecke.flows.schemas import schema_of
part = schema_of("flow")["$defs"]["FillDays"]
connection = BaseConnection.parse({"type": "share", "folder": "sales"})
print(json.dumps([part["description"], part["ports"], part["lazy"], part["required"], connection.identity()]))
"""


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """The package of the page, installed into a folder. The code blocks with a title are its files."""
    package, site = tmp_path_factory.mktemp("package"), tmp_path_factory.mktemp("site")
    files = dict(re.findall(r'```\w+ title="([^"]+)"\n(.*?)```', PAGE.read_text(), re.DOTALL))
    files["src/datenstrecke_calendar/__init__.py"] = ""
    for path, text in files.items():
        (package / path).parent.mkdir(parents=True, exist_ok=True)
        (package / path).write_text(text)
    subprocess.run(["uv", "pip", "install", "--no-deps", "--target", str(site), str(package)], check=True)
    return package, site


@pytest.fixture
def run(installed, tmp_path):
    """Run Python in a project with the flow of the page, with or without the plugin."""
    package, site = installed
    (tmp_path / "flows").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "datenstrecke.yaml").write_text("version: 2\nproject: calendar\n")
    (tmp_path / "flows/visits.yaml").write_text((package / "flows/visits.yaml").read_text())
    (tmp_path / "data/visits.csv").write_text("day,visits\n2026-12-01,10\n2026-12-02,12\n2026-12-05,7\n")

    def call(code, *arguments, plugin=True):
        paths = [str(site)] if plugin else []
        environment = {**os.environ, "PYTHONPATH": os.pathsep.join([*paths, str(REPOSITORY)])}
        done = subprocess.run(
            [sys.executable, "-c", code, *arguments], cwd=tmp_path, env=environment, capture_output=True, text=True
        )
        return done.stdout + done.stderr

    return call


@pytest.fixture
def broken(installed):
    """Two more packages. One cannot be imported, and a field of the other has a type that does not exist."""
    modules = {
        "tides": "from datenstrecke.checks import BaseCheck\nimport no_such_library\n",
        "moons": """\
from datenstrecke.checks import BaseCheck


class Moon(BaseCheck):
    moon: "Phase"

    def verdict(self, values, subject): ...
""",
    }
    _, site = installed
    for name, text in modules.items():
        about = site / f"{name}-1.0.dist-info"
        about.mkdir()
        (about / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n")
        (about / "entry_points.txt").write_text(f"[datenstrecke.checks]\n{name} = {name}\n")
        (site / f"{name}.py").write_text(text)
    yield
    for name in modules:
        shutil.rmtree(site / f"{name}-1.0.dist-info")


def test_a_broken_package_stops_nothing_else(run, broken, tmp_path):
    told = run(RUN, "check")
    tides = (
        "The package tides 1.0 is broken, so tides was left out. ModuleNotFoundError: No module named 'no_such_library'"
    )
    assert f"warning project: {tides}" in told
    assert "The package moons 1.0 is broken, so moons was left out. PydanticUndefinedAnnotation: name 'Phase'" in told
    assert "ok     3 datasets and 2 transforms in 1 flows" in told
    assert "built  fill_visits" in run(RUN, "build")
    # Whoever uses what it brought reads why it is not there.
    flow = tmp_path / "flows/visits.yaml"
    flow.write_text(flow.read_text().replace("every_day: day", "tide: day"))
    [line] = [line for line in run(RUN, "check").splitlines() if "visits_by_day: Unknown type tide. The" in line]
    assert tides in line


def test_a_connection_that_nothing_provides_fails_where_it_is_used(run, tmp_path):
    (tmp_path / "connections.yaml").write_text("sales: {type: share, folder: sales}\n")
    assert "ok     3 datasets" in run(RUN, "check")
    assert "Unknown type every_day" in run(RUN, "check", plugin=False)
    (tmp_path / "flows/visits.yaml").write_text("datasets:\n  visits: {connection: sales, path: visits.csv}\n")
    assert "error  flows/visits.yaml:2: visits: Unknown connection type share" in run(RUN, "check", plugin=False)


def test_a_project_uses_everything_that_a_package_adds(run):
    assert "ok     3 datasets and 2 transforms in 1 flows" in run(RUN, "check")
    built = run(RUN, "build")
    assert re.findall(r"built +(\w+) +\w+ +rows=(\d+)", built) == [("fill_visits", "5"), ("add_weekday", "5")]
    rows = run(RUN, "preview", "visits_by_weekday")
    assert "│ 2026-12-03 ┆ null   ┆ 4       │" in rows
    assert "pl.col('day').dt.weekday().alias('weekday')" in run(RUN, "export", "add_weekday")


def test_the_check_of_a_package_blocks(run, tmp_path):
    flow = tmp_path / "flows/visits.yaml"
    flow.write_text(flow.read_text().replace("type: fill_days", "type: sort").replace("on: day", "order: [day]"))
    assert "every_day: day: 2 days are missing" in run(RUN, "build")


def test_the_schema_says_what_the_studio_needs(run):
    about, ports, lazy, required, address = json.loads(run(DESCRIBE))
    assert about == "Adds a row for each day that is missing. Its other columns are null."
    table = {"kind": "table", "required": True}
    assert ports == {"inputs": {"data": table}, "outputs": {"data": "table"}, "more": None}
    assert (lazy, required, address) == (True, ["outputs", "on"], "/mnt/share/sales")


def test_without_the_package_its_types_are_unknown(run):
    told = run(RUN, "check", plugin=False)
    assert "fill_visits: Unknown type fill_days" in told
    assert "visits_by_day: Unknown type every_day" in told
    assert "add_weekday: Unknown type weekday" in told
