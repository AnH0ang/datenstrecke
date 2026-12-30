import sys
from typing import Any

from datenstrecke.cli.base_workspace import BaseWorkspaceCommand
from datenstrecke.flows.flowtest import flow_tests_run


class Command(BaseWorkspaceCommand):
    help = "Run the flow tests in tests/*.yaml against their fixtures."

    def handle(self, *args: Any, **options: Any) -> None:
        results = flow_tests_run(self.valid(options))
        for result in results:
            self.stdout.write(f"  {'pass' if result.passed else 'FAIL'}  {result.name}  ({result.file})")
            if not result.passed:
                self.stdout.write(result.message)
        self.stdout.write(f"{sum(result.passed for result in results)} of {len(results)} tests passed")
        if not all(result.passed for result in results):
            sys.exit(1)
