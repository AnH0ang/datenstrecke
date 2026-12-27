"""Flow tests: a transform on a few rows of fixture data, compared with the rows it should give."""

from pathlib import Path
from typing import Any

import polars as pl
from polars.exceptions import PolarsError
from polars.testing import assert_frame_equal
from pydantic import BaseModel, Field, ValidationError

from datenstrecke.engine.connections.formats import Storage, format_of
from datenstrecke.engine.documents import DocumentError, document_load, plain
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.transforms import BaseLazyTransform
from datenstrecke.engine.workspace import Workspace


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


def fixture(root: Path, path: str) -> pl.LazyFrame:
    options = {"try_parse_dates": True} if path.endswith(".csv") else {}
    return format_of(path).scan(str(root / "tests" / path), options, Storage())


def case_run(workspace: Workspace, root: Path, case: Case) -> None:
    transform = workspace.project.transforms.get(case.transform)
    if not isinstance(transform, BaseLazyTransform):
        raise DefinitionError(f"{case.transform} is not a transform that works on rows alone")
    for port in transform.inputs:
        if port not in case.inputs:
            raise DefinitionError(f"The test gives no rows for the input {port}")
    frames = {port: fixture(root, path) for port, path in case.inputs.items()}
    found = transform.compile(frames, workspace.context)
    for port, path in case.expect.items():
        if port not in found:
            raise DefinitionError(f"{case.transform} has no output {port}. It gives: {', '.join(found)}")
        rows, expected = found[port].collect(), fixture(root, path).collect()
        casts: Any = {name: dtype for name, dtype in rows.schema.items() if name in expected.columns}
        assert_frame_equal(rows, expected.cast(casts), check_row_order=False)


def flow_tests_run(workspace: Workspace) -> list[TestResult]:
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
                case_run(workspace, root, Case.model_validate(value))
            except (AssertionError, DefinitionError, StepError, PolarsError, ValidationError, OSError) as error:
                message = str(error).strip() or "The rows differ"
            results.append(TestResult(file=file, name=name, transform=transform, passed=not message, message=message))
    return results
