"""Checks what comes from a git host as if it were on `main`, and shows the result there beside the commit."""

import httpx
import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.hosts import BaseHost, Verdict, host_of
from datenstrecke.projects.models import MAIN, Project, RemoteBranch
from datenstrecke.projects.selectors.projects import changes_link
from datenstrecke.projects.selectors.reviews import review_rules_get
from datenstrecke.runs.services.gate import gate_check

logger = structlog.get_logger(__name__)

PASSING = {"pool_offline", "temporal_offline", "timeout", "infrastructure", "task_failed"}
"""Errors that say nothing about the commit. The next look tries again."""
CHECKS = 5
"""How many branches are checked after one look. The next look comes soon."""


def remote_gate(*, project: Project, branch: str, commit: str) -> int:
    """What a commit from the git host has to pass. Nobody can approve one there in a way that counts here."""
    if review_rules_get(project=project).publish:
        message = _("This project asks for a second person before a publish, so publish the branch in the Studio")
        raise ApplicationError(message, code="review_missing")
    return gate_check(project=project, branch=branch, commit=commit, reviewed=False)


def checks_start(*, project: Project, again: bool) -> None:
    """Have the branches checked that are new on the git host. Each one is a workflow of its own."""
    if host_of(project) is None:
        return
    agreed = repositories.heads_under(project.folder, repositories.AGREED)
    # With `again`, a check that went wrong counts as none.
    done = {item.name: item.checked for item in project.remote_branches.all() if not (again and item.check_error)}
    # The newest come first.
    waiting = [
        branch
        for branch in repositories.branch_list(project.folder)
        if branch.name != MAIN
        and branch.ahead
        and agreed.get(branch.name) == branch.commit.id
        and done.get(branch.name) != branch.commit.id
    ]
    for branch in waiting[:CHECKS]:
        arguments = [str(project.id), branch.name, branch.commit.id]
        name = f"remote-check:{project.id}:{branch.commit.id}"
        temporal.workflow_start("remote_check", *arguments, id=name, pool=temporal.GIT, fair=project.space)


def remote_check(*, project_id: str, branch: str, commit: str) -> None:
    """Check a branch as it would be on `main`, and tell the git host, which shows it on the pull request."""
    project = Project.objects.select_related("organization").filter(id=project_id).first()
    host = host_of(project) if project else None
    if project is None or host is None:
        return
    waiting = Verdict("pending", "The check is running", changes_link(project=project, branch=branch))
    problem = verdict_send(project=project, host=host, commit=commit, verdict=waiting)
    if not problem:
        verdict = verdict_get(project=project, branch=branch, commit=commit)
        problem = verdict_send(project=project, host=host, commit=commit, verdict=verdict)
    # Also after a failure, or the next look would try it once more.
    values = {"checked": commit, "check_error": problem}
    RemoteBranch.objects.update_or_create(project=project, name=branch, defaults=values)


def verdict_get(*, project: Project, branch: str, commit: str) -> Verdict:
    link = changes_link(project=project, branch=branch)
    try:
        # Together with the newest `main`, as it will be after the merge.
        merged = repositories.merge(
            project.folder,
            source=MAIN,
            target=commit,
            message=f"Try {branch}",
            author="datenstrecke",
            email=repositories.SYNC,
            move=False,
        )
        if merged.commit is None:
            return Verdict("failure", f"It conflicts with main in {', '.join([*merged.conflicts][:3])}", link)
        tests = remote_gate(project=project, branch=branch, commit=merged.commit)
    except ApplicationError as error:
        if error.code in PASSING:
            raise
        return Verdict("failure", error.message, link)
    passed = f" and {tests} flow {'test' if tests == 1 else 'tests'}" if tests else ""
    return Verdict("success", f"The check for prod{passed} passed", link)


def verdict_send(*, project: Project, host: BaseHost | None, commit: str, verdict: Verdict) -> str:
    """Tell the git host. The answer says why it did not work, and is empty when it did."""
    if host is None:
        return ""
    try:
        host.verdict_send(commit, verdict)
    except (OSError, ApplicationError, httpx.HTTPError) as error:
        text = error.message if isinstance(error, ApplicationError) else str(error) or type(error).__name__
        logger.warning("the git host did not take the result of a check", project=project.slug, error=text)
        advice = "Its token has to be allowed to write commit statuses"
        return f"The git host did not take the result of the check: {text}. {advice}"[:500]
    return ""
