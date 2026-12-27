"""Reading and writing the files of a project. Almost every request starts with it."""

from pytest_benchmark.fixture import BenchmarkFixture

from datenstrecke.engine.documents import document_read
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.loading import project_load


def test_load_new_files(benchmark: BenchmarkFixture, files: dict[str, str]) -> None:
    """The first request after a commit that touched every flow."""
    # CodSpeed would hand `args` to the setup as well, and pytest-benchmark does not.
    project = benchmark.pedantic(lambda: project_load(files), setup=document_read.cache_clear, rounds=10)
    assert len(project.needs) == 100
    assert not project.diagnostics


def test_load_known_files(benchmark: BenchmarkFixture, files: dict[str, str]) -> None:
    """Every other request: the parsed files are still in the cache."""
    project_load(files)
    assert len(benchmark(project_load, files).needs) == 100


def test_format_flow(benchmark: BenchmarkFixture, files: dict[str, str]) -> None:
    """What happens to a flow when the Studio saves it."""
    text = files["flows/region_1.yaml"]
    assert benchmark(document_format, text).count("\n") >= text.count("\n")
