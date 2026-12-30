import logging
import sys
from typing import Any

from django.core.management.base import CommandParser

from datenstrecke.cli.base_workspace import BaseWorkspaceCommand, params_parse
from datenstrecke.cli.server import project_key, remote, server_arguments, server_known
from datenstrecke.projects.local import LocalProject, root_find
from datenstrecke.runs.executor import StepResult, plan_run
from datenstrecke.runs.plan import plan_create

WORDS = {"reused": "reuse", "kept": "keep", "inlined": "inline", "failed": "FAIL", "skipped": "skip"}


class Command(BaseWorkspaceCommand):
    help = "Bring datasets up to date, in this process or on the server."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("targets", nargs="*", help="Datasets, transforms or flows. None means everything.")
        parser.add_argument("--force", action="store_true", help="Run the targets even if they are current")
        parser.add_argument(
            "--approve",
            action="append",
            default=[],
            metavar="DATASET",
            help="Approve a dataset that waits for a person. May be repeated",
        )
        parser.add_argument(
            "--remote", dest="on_server", action="store_true", help="Start the build on the server instead"
        )
        server_arguments(parser)
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:
        targets, force, env = options["targets"], options["force"], options["env"]
        if options["on_server"]:
            url, token = server_known(options)
            body = {"targets": targets, "force": force, "params": params_parse(options["param"])}
            path = f"projects/{project_key(options['project'])}/build?env={env}"
            answer = remote(url, token, path, {**body, "run_date": options["day"]})
            self.stdout.write(f"Run {answer['id']} is {answer['status']}")
            return
        logging.basicConfig(level=logging.WARNING, format="%(message)s", stream=sys.stderr)
        workspace = self.valid(options)
        results = plan_run(
            workspace,
            plan_create(workspace, targets, force=force),
            publish=LocalProject(root_find(options["project"]), env).publish,
            report=self.result_show,
            approved=frozenset(options["approve"]),
        )
        if any(result.status in ("failed", "waiting") for result in results):
            sys.exit(1)

    def result_show(self, result: StepResult) -> None:
        """One line per step, and one for each check that did not pass."""
        rows = f"rows={result.rows:,}" if result.rows is not None else ""
        # What was built says how much. Anything else says why nothing was built.
        detail = result.error or rows or ("" if result.status == "built" else result.reason)
        shown = WORDS.get(result.status, result.status)
        self.stdout.write(f"  {shown:<6} {result.node:<18} {result.fingerprint:<12}  {detail}".rstrip())
        for item in result.checks:
            if item.status != "passed":
                self.stdout.write(f"         {item.severity:<6} {item.node}: {item.label}: {item.detail}")
