"""Flow tests: a transform on a few rows of fixture data, compared with the rows it should give."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import polars as pl
from polars.exceptions import PolarsError
from polars.testing import assert_frame_equal
from pydantic import BaseModel, Field, ValidationError

from datenstrecke.connections.types.file_format import Storage
from datenstrecke.connections.types.formats import format_of
from datenstrecke.core.documents import DocumentError, document_load, plain
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.family import BaseSpec
from datenstrecke.runs.workspace import Workspace
from datenstrecke.transforms import BaseLazyTransform


class Case(BaseSpec):
    """One entry of `tests/*.yaml`. Fixture paths are relative to `tests/`."""

    transform: str
    inputs: dict[str, str] = Field(description="Input port to the file with its rows")
    expect: dict[str, str] = Field(min_length=1, description="Output port to the file with the rows it should give")


class TestResult(BaseModel):
    __test__ = False

    file: str
    name: str
    transform: str
    passed: bool
    message: str = ""


def fixture(root: Path, path: str, drafts: Mapping[str, str]) -> pl.LazyFrame:
    options = {"try_parse_dates": True} if path.endswith(".csv") else {}
    draft = drafts.get(f"tests/{path}")
    if draft is not None:
        return format_of(path).read(draft.encode(), options)
    place = root / "tests" / path
    # A test says how its rows differ, so it may not name a file of the worker.
    if not place.resolve().is_relative_to(root.resolve()):
        raise DefinitionError(f"{path} is not a file of the project")
    return format_of(path).scan(str(place), options, Storage())


def case_run(workspace: Workspace, root: Path, case: Case, drafts: Mapping[str, str]) -> None:
    transform = workspace.project.transforms.get(case.transform)
    if not isinstance(transform, BaseLazyTransform):
        raise DefinitionError(f"{case.transform} is not a transform that works on rows alone")
    for port in transform.inputs:
        if port not in case.inputs:
            raise DefinitionError(f"The test gives no rows for the input {port}")
    frames = {port: fixture(root, path, drafts) for port, path in case.inputs.items()}
    found = transform.compile(frames, workspace.context)
    for port, path in case.expect.items():
        if port not in found:
            raise DefinitionError(f"{case.transform} has no output {port}. It gives: {', '.join(found)}")
        rows, expected = found[port].collect(), fixture(root, path, drafts).collect()
        casts: Any = {name: dtype for name, dtype in rows.schema.items() if name in expected.columns}
        assert_frame_equal(rows, expected.cast(casts), check_row_order=False)


def flow_tests_run(workspace: Workspace, drafts: Mapping[str, str] = {}) -> list[TestResult]:
    """`drafts` are fixtures that are in no folder yet, by path. A drafted `tests/*.yaml` is in the workspace."""
    files, root = workspace.project.files, workspace.project.root
    assert root
    results = []
    for file in sorted(path for path in files if path.startswith("tests/") and path.endswith(".yaml")):
        try:
            entries = plain(document_load(files[file]))
        except DocumentError as error:
            results.append(TestResult(file=file, name="", transform="", passed=False, message=error.message))
            continue
        for name, value in entries.items():
            transform = str(value.get("transform", "")) if isinstance(value, dict) else ""
            message = ""
            try:
                case_run(workspace, root, Case.model_validate(value), drafts)
            except (AssertionError, DefinitionError, StepError, PolarsError, ValidationError, OSError) as error:
                message = str(error).strip() or "The rows differ"
            results.append(TestResult(file=file, name=name, transform=transform, passed=not message, message=message))
    return results
