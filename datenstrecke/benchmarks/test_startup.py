"""Every build step and every preview starts the engine in a process of its own."""

import subprocess
import sys

from pytest_benchmark.fixture import BenchmarkFixture


def test_start_engine(benchmark: BenchmarkFixture) -> None:
    """What the engine imports before it looks at its task."""
    command = [sys.executable, "-c", "import datenstrecke.engine.runtime"]
    assert benchmark.pedantic(subprocess.run, args=(command,), rounds=5, warmup_rounds=1).returncode == 0
