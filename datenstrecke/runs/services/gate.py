"""What a commit has to pass before it becomes `main`, whether somebody publishes it or the git host brings it."""

from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services.tasks import task_run
from datenstrecke.projects.models import PROD, Project, environment_of
from datenstrecke.runs.services.contracts import contract_check


def gate_check(*, project: Project, branch: str, commit: str, reviewed: bool) -> int:
    """Check a commit as `prod` would see it, compare it with what others count on, and run its flow tests.

    `reviewed` says that somebody has approved what it takes away from others. Returns the number of flow tests.
    """
    answer = task_run(project=project, environment=PROD, commit=commit, task="inspect")
    wrong = [item for item in answer["diagnostics"] if item["severity"] == "error"]
    if wrong:
        rest = [{"code": item["code"], "detail": item["message"], "attr": item["node"]} for item in wrong[1:20]]
        message = f"{wrong[0]['file']}:{wrong[0]['line']}: {wrong[0]['message']}"
        raise ApplicationError(
            _("The check in prod failed. {message}"), code="check_failed", extra=rest, values={"message": message}
        )
    if not reviewed:
        contract = contract_check(project=project, branch=branch, commit=commit, checked=answer)
        texts = contract.texts(branch)
        if texts:
            rest = [{"code": "contract_broken", "detail": text, "attr": None} for text in texts[1:20]]
            message = _("{texts}. Publishing it needs the approval of somebody who has no commit on {branch}")
            raise ApplicationError(
                message, code="contract_broken", extra=rest, values={"texts": texts[0], "branch": branch}
            )
    # They run as on the page of the branch, so what is shown there is what counts here.
    environment = environment_of(branch)
    tests = task_run(project=project, environment=environment, commit=commit, task="test")["tests"]
    broken = [item for item in tests if not item["passed"]]
    if broken:
        rest = [{"code": "test_failed", "detail": item["message"], "attr": item["name"]} for item in broken[1:20]]
        name, reason = broken[0]["name"] or broken[0]["file"], broken[0]["message"].split("\n")[0]
        message = _("{broken} of {tests} flow tests fail. {name}: {reason}")
        raise ApplicationError(
            message,
            code="tests_failed",
            extra=rest,
            values={"broken": len(broken), "tests": len(tests), "name": name, "reason": reason},
        )
    return len(tests)
