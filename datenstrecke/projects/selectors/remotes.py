"""What is different between a project and its git host."""

from dataclasses import dataclass, field

from datenstrecke.projects import repositories
from datenstrecke.projects.hosts import host_of
from datenstrecke.projects.models import MAIN, Project, RemoteBranch


@dataclass(frozen=True)
class Remote:
    checks: bool
    problems: list[RemoteBranch]


@dataclass(frozen=True)
class Held:
    """Commits of the git host that did not come here."""

    source: str
    """`remote` for the same branch there, `remote-main` for `main` there. A merge into the branch takes it."""
    problem: str
    mergeable: bool
    """Whether a merge into this branch would bring them here."""
    conflicts: dict[str, str] = field(default_factory=dict)
    """Path to the text with conflict markers."""


@dataclass(frozen=True)
class RemoteSide:
    """What a branch has to do with the git host."""

    pull_request_url: str
    """Where to open a pull request. Empty when nobody knows the pages of the host."""
    check_error: str
    held: list[Held]


def remote_get(*, project: Project) -> Remote:
    problems = [branch for branch in project.remote_branches.order_by("name") if branch.text]
    return Remote(checks=project.remote_pull and host_of(project) is not None, problems=problems)


def remote_side_get(*, project: Project, branch: str) -> RemoteSide | None:
    if not project.remote_url or not project.remote_pull:
        return None
    folder, host = project.folder, host_of(project)
    known = {item.name: item for item in project.remote_branches.filter(name__in=[MAIN, branch])}
    there, head = repositories.heads_under(folder, repositories.INCOMING), repositories.commit_get(folder, branch).id
    held = []
    for name, source in ((branch, "remote"), (MAIN, "remote-main")):
        if name not in known or not known[name].problem:
            continue
        # What the branch has already only waits for the next look.
        missing = name in there and head != there[name] and not repositories.continues(folder, head, there[name])
        mergeable = missing and repositories.related(folder, head, there[name])
        ref = f"{repositories.INCOMING}{name}"
        conflicts = repositories.merge_preview(folder, source=ref, target=branch) if mergeable else {}
        if missing or name == branch:
            held.append(Held(source=source, problem=known[name].problem, mergeable=mergeable, conflicts=conflicts))
    return RemoteSide(
        pull_request_url=host.pull_request_url(branch) if host else "",
        check_error=known[branch].check_error if branch in known else "",
        held=held,
    )
