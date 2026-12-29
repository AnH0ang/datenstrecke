"""A new project from each starting point, as the command line creates it."""

import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.projects.templates import TEMPLATES, base, template_get
from datenstrecke.projects.tests.folders import Folder


@pytest.mark.parametrize("name", TEMPLATES)
def test_a_new_project_has_its_own_name_and_no_errors(name: str, tmp_path: Path) -> None:
    folder = Folder(tmp_path / "mine")
    template = template_get(name)
    for path, text in template.files("mine", source="/srv/datenstrecke").items():
        folder.write(path, text)
    template.seed(folder.root / "data", folder.root / "data")
    project = folder.project()
    assert project.manifest
    assert project.manifest.project == "mine"
    assert folder.check().diagnostics == []
    for path in ("pyproject.toml", "uv.lock"):
        text = (folder.root / path).read_text()
        assert 'name = "mine"' in text
        assert '"/srv/datenstrecke"' in text
        assert '"../' not in text


@pytest.mark.parametrize("name", TEMPLATES)
def test_a_checkout_leads_a_new_project_to_itself(name: str) -> None:
    files = template_get(name).files("mine")
    sources = tomllib.loads(files["pyproject.toml"])["tool"]["uv"]["sources"]
    assert sources == {"datenstrecke": {"path": str(base.REPOSITORY), "editable": True}}
    assert f'source = {{ editable = "{base.REPOSITORY}" }}' in files["uv.lock"]


@pytest.mark.parametrize("name", TEMPLATES)
def test_an_installed_package_leads_a_new_project_to_pypi(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "PACKAGED", base.REPOSITORY / "examples")
    template = template_get(name)
    files = template.files("mine")
    project = tomllib.loads(files["pyproject.toml"])
    assert project["tool"]["uv"] == {"package": False}
    [engine] = project["project"]["dependencies"]
    assert engine.startswith("datenstrecke[")
    assert engine.endswith(f"]>={version('datenstrecke')}")
    # uv keeps the versions of a lockfile that it corrects, so they stay the tested ones.
    lock = (base.REPOSITORY / "examples" / template.example / "uv.lock").read_text()
    assert files["uv.lock"] == lock.replace(f'name = "{template.example}"', 'name = "mine"')


@pytest.mark.parametrize("name", TEMPLATES)
def test_a_new_project_can_open_every_store_and_excel(name: str) -> None:
    lock = tomllib.loads(template_get(name).files("mine")["uv.lock"])
    needed = {"adlfs", "gcsfs", "s3fs", "paramiko", "fastexcel", "xlsxwriter"}
    assert needed <= {package["name"] for package in lock["package"]}


def test_an_unknown_template_is_refused() -> None:
    with pytest.raises(DefinitionError, match="empty, churn, bakery, bikeshare"):
        template_get("shop")
