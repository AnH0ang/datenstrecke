from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.services.runs import run_create


def build(project, actor, inline, environment="work", **options):
    run = run_create(project=project, environment=environment, actor=actor, **options)
    inline(str(run.id))
    run.refresh_from_db()
    return run


def statuses(run):
    return dict(run.nodes.values_list("node", "status"))


def edit(project, actor, old, new, path="flows/main.yaml"):
    hashes = {file.path: file.hash for file in repositories.file_list(folder_of("shop"), "work")}
    text = repositories.file_read(folder_of("shop"), "work", path)[0]
    assert old in text
    file = FileWrite(path=path, content=text.replace(old, new), base_hash=hashes[path])
    return commit_create(project=project, branch="work", message="Edit", files=[file], actor=actor)


def manifest_add(text):
    """Put more into the manifest of `shop` on `main`, as publishing a branch would."""
    manifest = repositories.file_read(folder_of("shop"), "main", "datenstrecke.yaml")[0]
    repositories.commit_write(
        folder_of("shop"), "main", {"datenstrecke.yaml": f"{manifest}\n{text}"}, "Edit", "Olga", ""
    )
