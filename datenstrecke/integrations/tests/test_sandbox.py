import sys
from pathlib import Path

import pytest

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import sandbox
from datenstrecke.integrations.processes import process_wait
from datenstrecke.integrations.runtime import Tenancy, answer_read, project_room
from datenstrecke.integrations.sandbox import Limits, Room, config_write, jailed, sandbox_active


@pytest.fixture(autouse=True)
def forgotten():
    sandbox_active.cache_clear()
    yield
    sandbox_active.cache_clear()


@pytest.fixture
def payload(server, settings):
    """What a step of a project is asked, with a dataset that another project shares."""
    for path in ("checkout", "envs/abc/bin", "store/theirs/totals/f1", "store/theirs/secret/f2"):
        (server / path).mkdir(parents=True)
    file = server / "store/theirs/totals/f1/data.parquet"
    return {
        "task": "node",
        "folder": "ours",
        "store": settings.DATENSTRECKE_STORE,
        "checkout": str(server / "checkout"),
        "shared": {"other/totals": {"file": str(file)}, "other/later": {"file": ""}},
    }


def room_of(payload, server):
    python = server / "envs/abc/bin/python"
    return project_room(payload, python=python, home=server / "home", tenancy=Tenancy("main"))


def test_a_step_sees_its_project_and_what_others_share(payload, server):
    room = room_of(payload, server)
    inside = {path.relative_to(server).as_posix() for path in (*room.read, *room.write) if path.is_relative_to(server)}
    assert inside == {"checkout", "envs/abc", "store/theirs/totals/f1", "store/ours", "data/ours", "home"}
    assert server / "store/theirs/totals/f1" in room.read
    assert {server / "store/ours", server / "data/ours"} <= {*room.write}


@pytest.mark.parametrize(("task", "written"), [("preview", {"store"}), ("session", set()), ("node", {"store", "data"})])
def test_only_a_step_writes_to_the_data_of_a_project(payload, server, task, written):
    room = room_of({**payload, "task": task}, server)
    assert {path.parent.name for path in room.write if path.name == "ours"} == written


def test_the_settings_of_the_jail(tmp_path):
    room = Room(read=(tmp_path / 'a "b"',), write=(tmp_path / "home",), limits=Limits(cpus=2), port=4000)
    text = config_write(room, tmp_path)
    assert f'src: "{tmp_path}/a \\"b\\""' in text
    assert f'dst: "{tmp_path}/home" is_bind: true rw: true' in text
    assert "max_cpus: 2" in text
    assert 'tcp_ports: "127.0.0.1/4000"' in text
    assert "symlinkat" in text
    assert "symlinkat" not in config_write(Room(links=True), tmp_path)


def test_a_program_runs_as_it_is_without_the_sandbox(tmp_path):
    with jailed(["true"], folder=tmp_path, environment={"A": "1"}, room=Room()) as started:
        assert started == (["true"], {"A": "1"})


@pytest.mark.parametrize(
    ("mode", "store", "open"),
    [("auto", "s3://acme/store", True), ("on", "s3://acme/store", False), ("auto", "/var/lib/store", False)],
)
def test_a_bucket_needs_the_metadata_unless_the_operator_insists(settings, monkeypatch, tmp_path, mode, store, open):
    monkeypatch.setattr(sandbox, "sandbox_active", lambda: True)
    settings.SANDBOX, settings.DATENSTRECKE_STORE, settings.REACHABLE_NETWORKS = mode, store, []
    with jailed(["true"], folder=tmp_path, environment={}, room=Room()) as (command, environment):
        assert command[0] == "nsjail"
        assert ("169.254.0.0/16" in environment["REACHABLE"].split()) == open
        assert ("169.254.0.0/16" in environment["CLOSED"].split()) != open


def test_a_machine_that_cannot_build_a_jail(settings, monkeypatch):
    monkeypatch.setattr(sandbox, "sandbox_try", lambda: "clone: Operation not permitted")
    settings.SANDBOX = "auto"
    assert not sandbox_active()
    sandbox_active.cache_clear()
    settings.SANDBOX = "on"
    with pytest.raises(RuntimeError, match="Operation not permitted"):
        sandbox_active()


def wait(code, tmp_path, **limits):
    environment = {"PATH": "/usr/bin:/bin"}
    command = [sys.executable, "-c", code]
    return process_wait(
        command, tmp_path, environment, lambda: None, lambda text: None, room=Room(limits=Limits(**limits))
    )


def test_a_step_that_takes_too_much_memory_is_stopped(tmp_path):
    code = "import time; held = bytearray(300_000_000); held[::4096] = b'x' * len(held[::4096]); time.sleep(20)"
    with pytest.raises(ApplicationError) as stopped:
        wait(code, tmp_path, memory=100_000_000)
    assert stopped.value.code == "limit_memory"
    assert wait("print(1)", tmp_path, memory=1_000_000_000)[0] == 0


def test_a_step_that_takes_too_long_is_stopped(tmp_path):
    with pytest.raises(ApplicationError) as stopped:
        wait("import time; time.sleep(20)", tmp_path, seconds=1)
    assert stopped.value.code == "limit_seconds"


def test_an_answer_has_to_be_a_file(tmp_path):
    (tmp_path / "secret").write_text("{}")
    link = tmp_path / "result.json"
    link.symlink_to(tmp_path / "secret")
    assert answer_read(link) is None
    assert answer_read(Path(tmp_path)) is None
    assert answer_read(tmp_path / "secret") == {}
