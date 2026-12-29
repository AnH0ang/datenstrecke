"""From a branch to `prod`."""

import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.reviews import branch_review_get
from datenstrecke.projects.services.branches import branch_merge
from datenstrecke.projects.services.remotes import remote_push
from datenstrecke.runs.models import Run
from datenstrecke.runs.services.runs import run_create
from datenstrecke.runs.services.triggers import trigger_sync
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


def branch_publish(
    *, project: Project, branch: str, build: bool, actor: User, unreviewed: bool = False
) -> tuple[str, Run | None]:
    """Check a branch as `prod` would see it, test it, merge it, and bring schedules and `prod` up to date.

    `unreviewed` goes on without the approval that the project asks for. The caller checks who may do that.
    """
    current = next((item for item in repositories.branch_list(project.slug) if item.name == branch), None)
    if current is None or branch == MAIN:
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    if current.behind:
        raise ApplicationError(_("main has newer commits. Update the branch first"), code="behind_main")
    if not current.ahead:
        raise ApplicationError(_("The branch changes nothing"), code="nothing_to_do")
    if not unreviewed and branch_review_get(project=project, branch=branch, commit=current.commit.id).missing:
        message = _("{branch} needs the approval of somebody who has no commit on it")
        raise ApplicationError(message, code="review_missing", values={"branch": branch})
    answer = task_run(project=project, environment=PROD, commit=current.commit.id, task="inspect")
    wrong = [item for item in answer["diagnostics"] if item["severity"] == "error"]
    if wrong:
        rest = [{"code": item["code"], "detail": item["message"], "attr": item["node"]} for item in wrong[1:20]]
        message = f"{wrong[0]['file']}:{wrong[0]['line']}: {wrong[0]['message']}"
        raise ApplicationError(
            _("The check in prod failed. {message}"), code="check_failed", extra=rest, values={"message": message}
        )
    # They run as on the page of the branch, so what is shown there is what counts here.
    tests = task_run(project=project, environment=branch, commit=current.commit.id, task="test")["tests"]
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
    commit = branch_merge(project=project, branch=branch, commit=current.commit.id, actor=actor)
    logger.info("branch published", project=project.slug, branch=branch, commit=commit, unreviewed=unreviewed)
    trigger_sync(project=project)
    remote_push(project=project)
    return commit, run_create(project=project, environment=PROD, actor=actor) if build else None
