"""The commands on a project folder: what they print, and the exit code that a script reads."""

import httpx
import pytest

from datenstrecke.cli.tests.utils import command_run
from datenstrecke.projects.tests.folders import Folder

FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}

transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - group_by:
          by: [kind]
          agg: {amount: SUM(amount)}
"""
TESTS = """\
sums:
  transform: sum_up
  inputs: {data: orders.csv}
  expect: {data: totals.csv}
"""


@pytest.fixture
def sums(folder: Folder) -> Folder:
    folder.write("flows/main.yaml", FLOW)
    return folder


def run(folder: Folder, name: str, *arguments: str) -> tuple[int, str]:
    done = command_run(name, *arguments, "-C", str(folder.root))
    return done.exit_code, done.output


def test_a_plan_says_what_a_build_would_do_and_a_build_does_it(sums: Folder) -> None:
    code, planned = run(sums, "plan")
    assert code == 0
    assert [line.split()[:2] for line in planned.splitlines()] == [["inline", "orders"], ["build", "sum_up"]]
    code, built = run(sums, "build")
    assert code == 0
    assert "  built  sum_up" in built
    assert "rows=3" in built
    assert [line.split()[:2] for line in run(sums, "plan")[1].splitlines()][1] == ["reuse", "sum_up"]
    assert "  build  sum_up" in run(sums, "plan", "totals", "--force")[1]


def test_a_step_that_fails_gives_exit_code_1(sums: Folder) -> None:
    sums.replace("flows/main.yaml", "SUM(amount)", "SUM(nothing)")
    code, told = run(sums, "build")
    assert code == 1
    assert "  FAIL   sum_up" in told


def test_a_project_that_is_wrong_gives_exit_code_2(sums: Folder) -> None:
    sums.replace("flows/main.yaml", "type: query", "type: quer")
    code, told = run(sums, "plan")
    assert code == 2
    assert "flows/main.yaml:5: sum_up: Unknown type quer" in told
    assert run(sums, "build", "--param", "x")[1] == "error  --param takes name=value, not x\n"
    assert run(sums, "build", "--date", "soon")[0] == 2


def test_a_preview_prints_rows_without_a_build(sums: Folder) -> None:
    code, told = run(sums, "preview", "totals", "--rows", "2")
    assert code == 0
    assert "shape: (2, 2)" in told
    assert run(sums, "preview", "nothing") == (2, "error  No dataset nothing\n")


def test_an_export_is_the_code_of_a_transform(sums: Folder) -> None:
    code, told = run(sums, "export", "sum_up")
    assert code == 0
    assert told.startswith("import polars as pl\n\n\ndef sum_up(data: pl.LazyFrame) -> pl.LazyFrame:\n")
    assert 'GROUP BY "kind"' in told
    assert run(sums, "export", "nothing") == (2, "error  No transform or model nothing\n")


def test_the_flow_tests_pass_or_give_exit_code_1(sums: Folder) -> None:
    sums.write("tests/main.yaml", TESTS)
    sums.write("tests/orders.csv", "kind,amount\na,1.0\na,2.0\nb,5.0\n")
    sums.write("tests/totals.csv", "kind,amount\na,3.0\nb,5.0\n")
    assert run(sums, "test") == (0, "  pass  sums  (tests/main.yaml)\n1 of 1 tests passed\n")
    sums.write("tests/totals.csv", "kind,amount\na,3.0\nb,6.0\n")
    code, told = run(sums, "test")
    assert code == 1
    assert "  FAIL  sums  (tests/main.yaml)" in told
    assert told.endswith("0 of 1 tests passed\n")


def test_the_format_is_current(sums: Folder) -> None:
    assert run(sums, "migrate") == (0, "Format version 2 is current. Nothing to migrate\n")
    sums.write("datenstrecke.yaml", "version: 1\nproject: shop\n")
    code, told = run(sums, "migrate")
    assert code == 2
    assert told.startswith("error  ")


class Server:
    """Stands in for the API of a server, and keeps what it was asked."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.asked: list[tuple[str, str, dict | None]] = []
        self.answers: dict[str, httpx.Response] = {}
        monkeypatch.setattr(httpx, "request", self.request)

    def request(self, method: str, url: str, json: dict | None, **options: object) -> httpx.Response:
        self.asked.append((method, url, json))
        return self.answers[url.rsplit("/", 1)[-1].split("?")[0]]


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    monkeypatch.setenv("DATENSTRECKE_URL", "https://data.test/")
    monkeypatch.setenv("DATENSTRECKE_TOKEN", "dst_x")
    return Server(monkeypatch)


def test_a_push_sends_the_files_with_the_hashes_that_the_server_has(sums: Folder, server: Server) -> None:
    server.answers["files"] = httpx.Response(200, json={"files": [{"path": "flows/main.yaml", "hash": "abc"}]})
    server.answers["commits"] = httpx.Response(200, json={"commit": "0123456789", "changed": True})
    assert run(sums, "push", "work", "-m", "Sum up") == (0, "Committed 0123456 to work\n")
    listed, committed = server.asked
    assert listed[:2] == ("GET", "https://data.test/api/v1/projects/shop/files?ref=work")
    assert committed[:2] == ("POST", "https://data.test/api/v1/projects/shop/commits")
    assert committed[2]
    assert (committed[2]["branch"], committed[2]["message"]) == ("work", "Sum up")
    hashes = {file["path"]: file["base_hash"] for file in committed[2]["files"]}
    assert (hashes["flows/main.yaml"], hashes["datenstrecke.yaml"]) == ("abc", None)
    server.answers["commits"] = httpx.Response(200, json={"commit": "0123456789", "changed": False})
    assert run(sums, "push", "work") == (0, "Nothing to push\n")


def test_a_build_can_start_on_the_server(sums: Folder, server: Server) -> None:
    server.answers["build"] = httpx.Response(200, json={"id": "r1", "status": "queued"})
    assert run(sums, "build", "totals", "--remote", "--env", "prod", "--param", "a=1") == (0, "Run r1 is queued\n")
    assert server.asked == [
        (
            "POST",
            "https://data.test/api/v1/projects/shop/build?env=prod",
            {"targets": ["totals"], "force": False, "params": {"a": "1"}, "run_date": None},
        )
    ]


def test_what_the_server_refuses_is_one_line(sums: Folder, server: Server) -> None:
    refused = {"errors": [{"detail": "No branch work"}]}
    server.answers["files"] = httpx.Response(404, json=refused)
    assert run(sums, "push", "work") == (2, "error  The server answered 404: No branch work\n")
    server.answers["files"] = httpx.Response(502, text="Bad Gateway")
    assert run(sums, "push", "work") == (2, "error  The server answered 502: Bad Gateway\n")


def test_a_command_for_a_server_needs_its_address_and_a_token(sums: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATENSTRECKE_URL", raising=False)
    monkeypatch.delenv("DATENSTRECKE_TOKEN", raising=False)
    told = "error  Give --url and --token, or set DATENSTRECKE_URL and DATENSTRECKE_TOKEN\n"
    assert run(sums, "push", "work") == (2, told)
    assert command_run("mcp").output == told
