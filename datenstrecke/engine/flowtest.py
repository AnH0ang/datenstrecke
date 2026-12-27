"""Flow tests: a transform on a few rows of fixture data, compared with the rows it should give."""

from dataclasses import replace
from pathlib import Path

import polars as pl
from polars.exceptions import PolarsError
from polars.testing import assert_frame_equal
from pydantic import BaseModel, Field, ValidationError

from datenstrecke.engine.documents import DocumentError, document_load, plain
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Strict
from datenstrecke.engine.formats import format_of
from datenstrecke.engine.project import Project
from datenstrecke.engine.transforms import LazyTransform


class Case(Strict):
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
    return format_of(path, None)[1].scan(str(root / "tests" / path), options, {})


def case_run(project: Project, context: Context, case: Case) -> None:
    transform = project.transforms.get(case.transform)
    if not isinstance(transform, LazyTransform):
        raise DefinitionError(f"{case.transform} is not a transform that works on rows alone")
    assert context.root
    for port in transform.inputs:
        if port not in case.inputs:
            raise DefinitionError(f"The test gives no rows for the input {port}")
    frames = {port: fixture(context.root, path) for port, path in case.inputs.items()}
    found = transform.compile(frames, context)
    for port, path in case.expect.items():
        if port not in found:
            raise DefinitionError(f"{case.transform} has no output {port}. It gives: {', '.join(found)}")
        rows = found[port].collect()
        expected = fixture(context.root, path).collect()
        casts = {name: dtype for name, dtype in rows.schema.items() if name in expected.columns}
        assert_frame_equal(rows, expected.cast(casts), check_row_order=False)  # type: ignore[arg-type]


def flow_tests_run(project: Project, context: Context) -> list[TestResult]:
    results = []
    context = replace(context, root=project.root)
    for file in sorted(path for path in project.files if path.startswith("tests/") and path.endswith(".yaml")):
        try:
            entries = plain(document_load(project.files[file]))
        except DocumentError as error:
            results.append(TestResult(file=file, name="", transform="", passed=False, message=error.message))
            continue
        for name, value in entries.items():
            transform = str(value.get("transform", "")) if isinstance(value, dict) else ""
            result = TestResult(file=file, name=name, transform=transform, passed=True)
            try:
                case_run(project, context, Case.model_validate(value))
            except (AssertionError, DefinitionError, StepError, PolarsError, ValidationError, OSError) as error:
                result = result.model_copy(update={"passed": False, "message": str(error).strip()})
            results.append(result)
    return results
