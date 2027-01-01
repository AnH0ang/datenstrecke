import os
import subprocess
import sys

import pytest

from datenstrecke.notebooks.services.serving import marimo_configure


@pytest.mark.parametrize(
    ("project", "theme"),
    [("", "dark"), ('[tool.marimo.display]\ntheme = "light"\n', "light")],
    ids=["asked for", "set by the project"],
)
def test_a_notebook_has_the_theme_that_was_asked_for_unless_the_project_sets_one(tmp_path, project, theme):
    home = tmp_path / ".home"
    marimo_configure(home=home, theme="dark")
    (tmp_path / "pyproject.toml").write_text(project)
    shown = subprocess.run(
        [sys.executable, "-m", "marimo", "config", "show"],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"], "HOME": str(home)},
        capture_output=True,
        text=True,
        check=True,
    )
    assert f'theme = "{theme}"' in shown.stdout
