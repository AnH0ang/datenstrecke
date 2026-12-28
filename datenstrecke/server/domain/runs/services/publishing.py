"""From a branch to `prod`."""

import structlog
from litestar.concurrency import sync_to_thread

from datenstrecke.server.db import models as m
from datenstrecke.server.db.session import Session
from datenstrecke.server.domain.flows.tasks import task_run
from datenstrecke.server.domain.projects.services.branches import BranchService
from datenstrecke.server.domain.projects.services.projects import ProjectService
from datenstrecke.server.domain.runs.services.runs import RunService
from datenstrecke.server.domain.runs.services.triggers import TriggerService
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError

logger = structlog.get_logger(__name__)


async def branch_publish(
    session: Session, project: m.Project, branch: str, *, build: bool, actor: m.User
) -> tuple[str, m.Run | None]:
    """Check a branch as `prod` would see it, test it, merge it, and bring schedules and `prod` up to date."""
    branches = await sync_to_thread(repositories.branch_list, project.slug)
    current = next((item for item in branches if item.name == branch), None)
    if current is None or branch == m.MAIN:
        raise ApplicationError(f"No branch {branch}", code="unknown_ref")
    if current.behind:
        raise ApplicationError("main has newer commits. Update the branch first", code="behind_main")
    if not current.ahead:
        raise ApplicationError("The branch changes nothing", code="nothing_to_do")
    await branch_check(session, project, current.commit.id)
    await branch_test(session, project, branch, current.commit.id)
    commit = await BranchService(session).merge(project, branch, actor)
    # Git has the merge now, so the database has to know about it, whatever happens next.
    await session.commit()
    logger.info("branch published", project=project.slug, branch=branch, commit=commit)
    await TriggerService(session).sync(project)
    await ProjectService(session).push(project)
    run = await RunService(session).ask(project, m.PROD, actor=actor) if build else None
    return commit, run


async def branch_check(session: Session, project: m.Project, commit: str) -> None:
    answer = await task_run(session, project, m.PROD, "inspect", commit=commit)
    wrong = [item for item in answer["diagnostics"] if item["severity"] == "error"]
    if wrong:
        rest = [{"code": item["code"], "detail": item["message"], "attr": item["node"]} for item in wrong[1:20]]
        message = f"{wrong[0]['file']}:{wrong[0]['line']}: {wrong[0]['message']}"
        raise ApplicationError(f"The check in prod failed. {message}", code="check_failed", extra=rest)


async def branch_test(session: Session, project: m.Project, branch: str, commit: str) -> None:
    """The tests run as on the page of the branch, so what is shown there is what counts here."""
    tests = (await task_run(session, project, branch, "test", commit=commit))["tests"]
    broken = [item for item in tests if not item["passed"]]
    if broken:
        rest = [{"code": "test_failed", "detail": item["message"], "attr": item["name"]} for item in broken[1:20]]
        name, reason = broken[0]["name"] or broken[0]["file"], broken[0]["message"].split("\n")[0]
        message = f"{len(broken)} of {len(tests)} flow tests fail. {name}: {reason}"
        raise ApplicationError(message, code="tests_failed", extra=rest)
