"""Flow tests: a node on a few rows of fixture data, compared with the rows it should give."""

from dataclasses import replace
from pathlib import Path

import polars as pl
from polars.exceptions import PolarsError
from polars.testing import assert_frame_equal
from pydantic import BaseModel, ValidationError

from datenstrecke.engine.documents import DocumentError, document_load, plain
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Strict
from datenstrecke.engine.formats import format_of
from datenstrecke.engine.nodes import LazyNode
from datenstrecke.engine.project import Project


class Case(Strict):
    """One entry of `tests/*.yaml`. Fixture paths are relative to `tests/`."""

    node: str
    inputs: dict[str, str]
    expect: str
    output: str = ""


class TestResult(BaseModel):
    __test__ = False

    file: str
    name: str
    node: str
    passed: bool
    message: str = ""


def fixture(root: Path, path: str) -> pl.LazyFrame:
    options = {"try_parse_dates": True} if path.endswith(".csv") else {}
    return format_of(path, None)[1].scan(str(root / "tests" / path), options, {})


def case_run(project: Project, context: Context, case: Case) -> None:
    node = project.nodes.get(case.node)
    if not isinstance(node, LazyNode):
        raise DefinitionError(f"{case.node} is not a node that transforms data")
    assert context.root
    frames = {}
    for local, reference in node.references().items():
        if reference not in case.inputs:
            raise DefinitionError(f"The test gives no rows for {reference}")
        frames[local] = fixture(context.root, case.inputs[reference])
    found = node.compile(frames, context)[case.output].collect()
    expected = fixture(context.root, case.expect).collect()
    expected = expected.cast({name: dtype for name, dtype in found.schema.items() if name in expected.columns})  # type: ignore[arg-type]
    assert_frame_equal(found, expected, check_row_order=False)


def flow_tests_run(project: Project, context: Context) -> list[TestResult]:
    results = []
    context = replace(context, root=project.root)
    for file in sorted(path for path in project.files if path.startswith("tests/") and path.endswith(".yaml")):
        try:
            entries = plain(document_load(project.files[file]))
        except DocumentError as error:
            results.append(TestResult(file=file, name="", node="", passed=False, message=error.message))
            continue
        for name, value in entries.items():
            node = str(value.get("node", "")) if isinstance(value, dict) else ""
            result = TestResult(file=file, name=name, node=node, passed=True)
            try:
                case_run(project, context, Case.model_validate(value))
            except (AssertionError, DefinitionError, StepError, PolarsError, ValidationError, OSError) as error:
                result = result.model_copy(update={"passed": False, "message": str(error).strip()})
            results.append(result)
    return results
