"""`datenstrecke init`, which leaves the lockfile to uv."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from datenstrecke.engine.cli import app


def test_uv_locks_a_new_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\necho "$@" > called\n')
    uv.chmod(0o755)
    monkeypatch.setenv("UV", str(uv))
    done = CliRunner().invoke(app, ["init", str(tmp_path / "mine")])
    assert done.exit_code == 0
    assert (tmp_path / "mine" / "called").read_text() == "lock --quiet\n"
    assert "warn" not in done.output


@pytest.mark.parametrize("script", [None, "#!/bin/sh\nexit 1\n"], ids=["missing", "failing"])
def test_a_project_that_uv_did_not_lock_is_created_with_a_warning(
    script: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    uv = tmp_path / "uv"
    if script:
        uv.write_text(script)
        uv.chmod(0o755)
    monkeypatch.setenv("UV", str(uv))
    done = CliRunner().invoke(app, ["init", str(tmp_path / "mine")])
    assert done.exit_code == 0
    assert "Run uv lock in the project" in done.output
    assert (tmp_path / "mine" / "datenstrecke.yaml").exists()
