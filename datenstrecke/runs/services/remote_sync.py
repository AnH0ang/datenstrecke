"""Keeps the branches of a project and of its git host the same.

Three states decide what happens to a branch: how it is here, how it is there, and how it was when both sides last had
the same. So a branch that is missing on one side was either deleted there or is new on the other. Nothing that only one
side has is ever overwritten.
"""

from datetime import timedelta
from enum import Enum

import httpx
import pygit2
import structlog
from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.access.services import audit_record
from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.projects import repositories
from datenstrecke.projects.hosts import BaseHost, Verdict, host_of
from datenstrecke.projects.models import MAIN, PROD, Project, RemoteBranch
from datenstrecke.projects.selectors.reviews import review_rules_get
from datenstrecke.projects.services.branches import branch_delete, branch_take
from datenstrecke.projects.services.projects import project_describe
from datenstrecke.projects.services.remotes import sync_id
from datenstrecke.runs.services.gate import gate_check
from datenstrecke.runs.services.triggers import trigger_account_get, trigger_sync

logger = structlog.get_logger(__name__)

EVERY = timedelta(minutes=2)
"""How often somebody looks for new commits. The address of a server need not be open to the git host for that."""
RECENT = timedelta(days=30)
"""A branch that nobody has touched for longer stays on the git host until it gets a new commit."""
PASSING = {"pool_offline", "temporal_offline", "timeout", "infrastructure", "task_failed"}
"""Errors that say nothing about the commit. The next look tries again."""
CHECKS = 5
"""How many branches are checked after one look. The next look comes soon."""


class Act(Enum):
    NONE = "none"
    SEND = "send"
    REPLACE = "replace"
    """Send it, although it does not continue what is there. What is there has not changed since both had it."""
    TAKE = "take"
    JOIN = "join"
    """Both sides have new commits."""
    DROP_HERE = "drop here"
    DROP_THERE = "drop there"
    APART = "apart"
    """Only a person can say what should happen."""


def remotes_schedule() -> None:
    temporal.schedule_set("remotes", workflow="remotes", args=[], every=EVERY, pool=temporal.GIT)


def remotes_look() -> None:
    """Start a sync for each project whose git host can have something new."""
    for project in Project.objects.filter(remote_pull=True).exclude(remote_url="").select_related("organization"):
        temporal.workflow_start(
            "remote_sync", str(project.id), False, id=sync_id(project), pool=temporal.GIT, fair=project.space
        )


def act_choose(*, project: Project, name: str, here: str | None, there: str | None, agreed: str | None) -> Act:
    """What has to happen to a branch. The commits of the git host are known, if they are to come here."""
    folder = project.folder
    if here == there:
        return Act.NONE
    if not project.remote_pull:
        if here is None:
            return Act.NONE
        if there is None:
            return Act.SEND
        known = repositories.commit_known(folder, there)
        return Act.SEND if known and repositories.continues(folder, here, there) else Act.APART
    if there is None:
        return Act.DROP_HERE if here == agreed and name != MAIN else Act.SEND
    if here is None:
        if agreed == there:
            return Act.DROP_THERE
        recent = repositories.commit_get(folder, there).created_at > timezone.now() - RECENT
        # A branch such as `gh-pages` holds something else.
        return Act.TAKE if (recent or agreed) and repositories.related(folder, MAIN, there) else Act.NONE
    if repositories.continues(folder, here, there):
        return Act.SEND
    if repositories.continues(folder, there, here):
        return Act.TAKE
    if not repositories.related(folder, here, there):
        return Act.APART
    if name != MAIN and here == agreed:
        # Somebody has rewritten it there, and nobody has worked on it here.
        return Act.TAKE
    if name != MAIN and there == agreed:
        return Act.REPLACE
    return Act.JOIN


def remote_sync(*, project_id: str, again: bool = False) -> None:
    """Look at every branch on both sides, bring them together, and have the new ones checked.

    `again` also tries what did not work before, although nothing has changed since.
    """
    project = Project.objects.select_related("organization").filter(id=project_id).first()
    if project is None or not project.remote_url:
        return
    folder, url, token = project.folder, project.remote_url, project.remote_token
    data = {"remote_error": ""}
    try:
        there = repositories.remote_heads(folder, url, token)
        agreed = repositories.heads_under(folder, repositories.AGREED)
        if MAIN not in there:
            # An empty repository, also one that somebody has made anew. Nothing was deleted there.
            agreed = {}
        here = repositories.heads_under(folder, "refs/heads/")
        if project.remote_pull:
            changed = [name for name, commit in there.items() if here.get(name) != commit]
            repositories.remote_fetch(folder, url, token, changed)
        branches_sync(project=project, here=here, there=there, agreed=agreed, again=again)
        data["remote_synced_at"] = timezone.now()  # type: ignore[assignment]
    except pygit2.GitError as error:
        data["remote_error"] = str(error)[:500]
        logger.warning("the git host cannot be reached", project=project.slug, error=data["remote_error"])
    model_update(instance=project, fields=["remote_synced_at", "remote_error"], data=data)
    if not data["remote_error"] and project.remote_pull:
        checks_start(project=project, again=again)


def branches_sync(
    *, project: Project, here: dict[str, str], there: dict[str, str], agreed: dict[str, str], again: bool
) -> None:
    folder, problems = project.folder, {branch.name: branch for branch in project.remote_branches.all()}
    send: dict[str, bool] = {}
    gone: list[str] = []
    project.remote_branches.exclude(name__in={*here, *there}).delete()
    # `main` comes first, because a branch that was merged there is often deleted at the same time.
    for name in sorted({*here, *there, *agreed}, key=lambda name: (name != MAIN, name)):
        before, other, known = here.get(name), there.get(name), problems.get(name)
        seen = f"{before or ''} {other or ''}"
        if known and known.problem and known.seen == seen and not again:
            continue
        problem, passing = "", False
        try:
            act = act_choose(project=project, name=name, here=before, there=other, agreed=agreed.get(name))
            branch_act(project=project, name=name, act=act, here=before, there=other)
            if act in (Act.SEND, Act.REPLACE, Act.JOIN) or (act == Act.TAKE and head(project, name) != other):
                send[name] = act == Act.REPLACE
            elif act == Act.DROP_THERE:
                gone.append(name)
            elif act != Act.NONE or before == other:
                repositories.head_set(folder, f"{repositories.AGREED}{name}", other)
        except ApplicationError as error:
            problem, passing = error.message, error.code in PASSING
            logger.warning("branch is not the same on the git host", project=project.slug, branch=name, error=problem)
        branch_note(project=project, name=name, problem=problem, seen="" if passing else seen)
    refused = repositories.remote_push(folder, project.remote_url, project.remote_token, names=send, gone=gone)
    for name in [*send, *gone]:
        if name in refused:
            seen = f"{head(project, name) or ''} {there.get(name) or ''}"
            branch_note(project=project, name=name, problem=f"The git host refused it: {refused[name]}", seen=seen)
        else:
            repositories.head_set(folder, f"{repositories.AGREED}{name}", head(project, name))


def head(project: Project, name: str) -> str | None:
    """The commit that a branch has here now."""
    return repositories.heads_under(project.folder, "refs/heads/").get(name)


def branch_note(*, project: Project, name: str, problem: str, seen: str) -> None:
    """Remember why a branch is not the same on both sides, or that it is."""
    if problem:
        values = {"problem": problem[:500], "seen": seen}
        RemoteBranch.objects.update_or_create(project=project, name=name, defaults=values)
    else:
        project.remote_branches.filter(name=name).exclude(problem="").update(problem="", seen="")


def branch_act(*, project: Project, name: str, act: Act, here: str | None, there: str | None) -> None:
    """The part of it that happens here. What goes to the git host goes there in one piece afterwards."""
    folder, incoming = project.folder, f"{repositories.INCOMING}{name}"
    if act == Act.APART:
        if project.remote_pull:
            raise ApplicationError(
                _("The repository on the git host has another history. Connect an empty one, or make a project of it"),
                code="unrelated",
            )
        raise ApplicationError(
            _("{branch} has commits on the git host that are not here. Turn on taking them over, or they stay there"),
            code="remote_ahead",
            values={"branch": name},
        )
    if act == Act.DROP_HERE:
        branch_delete(project=project, name=name)
    if name == MAIN and here and there and act in (Act.TAKE, Act.JOIN):
        main_take(project=project, here=here, there=there)
    elif act == Act.TAKE and here and there:
        repositories.branch_move(folder, name, there, here)
    elif act == Act.TAKE and there:
        branch_take(project=project, name=name, commit=there)
    elif act == Act.JOIN:
        merged = repositories.merge(
            folder,
            source=incoming,
            target=name,
            message=f"Merge {name} of the git host",
            author="datenstrecke",
            email=repositories.SYNC,
        )
        conflict_check(name=name, merged=merged)


def conflict_check(*, name: str, merged: repositories.Merged) -> None:
    if merged.commit is None:
        paths = ", ".join([*merged.conflicts][:3])
        message = _("{branch} was changed here and on the git host, in the same lines of {paths}")
        raise ApplicationError(message, code="conflict", values={"branch": name, "paths": paths})


def main_take(*, project: Project, here: str, there: str) -> None:
    """Take the newest `main` of the git host over, once it has passed what a publish has to pass as well."""
    host = host_of(project)
    try:
        commit = there
        if not repositories.continues(project.folder, there, here):
            merged = repositories.merge(
                project.folder,
                source=there,
                target=MAIN,
                message="Merge main of the git host",
                author="datenstrecke",
                email=repositories.SYNC,
                move=False,
            )
            conflict_check(name=MAIN, merged=merged)
            commit = str(merged.commit)
        remote_gate(project=project, branch=MAIN, commit=commit)
    except ApplicationError as error:
        if error.code not in PASSING:
            verdict_send(project=project, host=host, commit=there, verdict=Verdict("failure", error.message))
        raise
    repositories.branch_move(project.folder, MAIN, commit, here)
    project_describe(project=project)
    trigger_sync(project=project)
    account = trigger_account_get(project=project)
    audit_record(
        actor=account, operation="remote_take", project=project.slug, environment=PROD, target=f"{MAIN} at {there[:7]}"
    )
    logger.info("main taken over from the git host", project=project.slug, commit=commit)
    verdict_send(project=project, host=host, commit=there, verdict=Verdict("success", "prod follows this commit"))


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
    agreed, known = repositories.heads_under(project.folder, repositories.AGREED), project.remote_branches
    done = {branch.name: branch.checked for branch in known.exclude(checked="")}
    failed = {*known.exclude(check_error="").values_list("name", flat=True)} if again else set()
    ahead = {branch.name: branch for branch in repositories.branch_list(project.folder) if branch.ahead}
    waiting = [
        branch
        for name, branch in ahead.items()
        if name != MAIN
        and agreed.get(name) == branch.commit.id
        and (done.get(name) != branch.commit.id or name in failed)
    ]
    for branch in sorted(waiting, key=lambda item: item.commit.created_at, reverse=True)[:CHECKS]:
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


def changes_link(*, project: Project, branch: str) -> str:
    return f"{settings.STUDIO_URL}/projects/{project.slug}/changes?env={branch}" if settings.STUDIO_URL else ""
