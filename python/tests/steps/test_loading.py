"""Loading step functions when one process works on several projects."""

from pathlib import Path

import pytest

from datenstrecke.errors import DefinitionError
from datenstrecke.steps.loading import step_load


def project(root: Path, module: str, package: bool) -> Path:
    """A project whose only step returns the name of the project."""
    (root / "steps").mkdir(parents=True)
    if package:
        (root / "steps/__init__.py").touch()
    (root / f"steps/{module}.py").write_text(f"def name() -> str:\n    return {root.name!r}\n")
    return root


@pytest.mark.parametrize("packages", [(True, False), (False, True), (True, True), (False, False)])
@pytest.mark.parametrize("modules", [("same", "same"), ("one", "two")])
def test_a_step_comes_from_its_own_project(
    tmp_path: Path, packages: tuple[bool, bool], modules: tuple[str, str]
) -> None:
    first = project(tmp_path / "first", modules[0], packages[0])
    second = project(tmp_path / "second", modules[1], packages[1])
    visits = [(first, modules[0]), (second, modules[1]), (first, modules[0])]
    assert [step_load(root, f"steps.{module}:name")() for root, module in visits] == ["first", "second", "first"]


def test_a_step_of_another_project_is_not_found(tmp_path: Path) -> None:
    first = project(tmp_path / "first", "one", package=False)
    second = project(tmp_path / "second", "two", package=False)
    step_load(first, "steps.one:name")
    with pytest.raises(DefinitionError, match=r"No module steps\.one in the project"):
        step_load(second, "steps.one:name")


def test_a_module_that_a_step_needs_is_no_module_of_the_project(tmp_path: Path) -> None:
    root = project(tmp_path / "first", "one", package=False)
    (root / "steps/broken.py").write_text("import nowhere\n")
    with pytest.raises(ModuleNotFoundError, match="nowhere"):
        step_load(root, "steps.broken:name")
    with pytest.raises(DefinitionError, match=r"steps\.one has no function nope"):
        step_load(root, "steps.one:nope")
