"""From a branch to `prod`."""

from dataclasses import dataclass

import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.catalog.selectors.offers import projects_missing
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, Project
from datenstrecke.projects.selectors.reviews import branch_review_get
from datenstrecke.projects.services.branches import branch_merge
from datenstrecke.projects.services.remotes import remote_push
from datenstrecke.runs.models import Run
from datenstrecke.runs.services.contracts import contract_check
from datenstrecke.runs.services.runs import run_create
from datenstrecke.runs.services.triggers import trigger_sync
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Published:
    commit: str
    run: Run | None
    missing: list[str]
    """The keys that `main` names in `shared` or in a dataset of another project, and that no project has.

    It tells which keys are free, so only the person who publishes may see it.
    """


def branch_publish(*, project: Project, branch: str, build: bool, actor: User, unreviewed: bool = False) -> Published:
    """Check a branch as `prod` would see it, test it, merge it, and bring schedules and `prod` up to date.

    `unreviewed` goes on without the approval that the project or a certified dataset asks for. The caller checks who
    may do that.
    """
    current = next((item for item in repositories.branch_list(project.folder) if item.name == branch), None)
    if current is None or branch == MAIN:
        raise ApplicationError(_("No branch {branch}"), code="unknown_ref", values={"branch": branch})
    if current.behind:
        raise ApplicationError(_("main has newer commits. Update the branch first"), code="behind_main")
    if not current.ahead:
        raise ApplicationError(_("The branch changes nothing"), code="nothing_to_do")
    review = branch_review_get(project=project, branch=branch, commit=current.commit.id)
    if not unreviewed and review.missing:
        message = _("{branch} needs the approval of somebody who has no commit on it")
        if review.nameless:
            message = _(
                "Nobody can approve {branch}, because a commit on it does not say which person stands behind it"
            )
        raise ApplicationError(message, code="review_missing", values={"branch": branch})
    answer = task_run(project=project, environment=PROD, commit=current.commit.id, task="inspect")
    wrong = [item for item in answer["diagnostics"] if item["severity"] == "error"]
    if wrong:
        rest = [{"code": item["code"], "detail": item["message"], "attr": item["node"]} for item in wrong[1:20]]
        message = f"{wrong[0]['file']}:{wrong[0]['line']}: {wrong[0]['message']}"
        raise ApplicationError(
            _("The check in prod failed. {message}"), code="check_failed", extra=rest, values={"message": message}
        )
    if not unreviewed and not review.approved:
        contract = contract_check(project=project, branch=branch, commit=current.commit.id, checked=answer)
        texts = contract.texts(branch)
        if texts:
            rest = [{"code": "contract_broken", "detail": text, "attr": None} for text in texts[1:20]]
            message = _("{texts}. Publishing it needs the approval of somebody who has no commit on {branch}")
            raise ApplicationError(
                message, code="contract_broken", extra=rest, values={"texts": texts[0], "branch": branch}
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
    run = run_create(project=project, environment=PROD, actor=actor) if build else None
    return Published(commit, run, projects_missing(project=project))
