"""A new project from each starting point, as the command line creates it."""

from pathlib import Path

import pytest

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.templates import TEMPLATES, template_get
from datenstrecke.engine.tests.conftest import Folder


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


def test_an_unknown_template_is_refused() -> None:
    with pytest.raises(DefinitionError, match="empty, churn, bikeshare"):
        template_get("shop")
