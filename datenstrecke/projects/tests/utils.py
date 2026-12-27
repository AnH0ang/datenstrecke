from datenstrecke.projects import repositories
from datenstrecke.projects.services.commits import FileWrite, commit_create

PATH = "flows/main.yaml"


def hash_of(branch="work", path=PATH):
    return next(file.hash for file in repositories.file_list("shop", branch) if file.path == path)


def save(project, actor, text, branch="work", path=PATH, base="now"):
    base = hash_of(branch, path) if base == "now" else base
    files = [FileWrite(path=path, content=text, base_hash=base)]
    return commit_create(project=project, branch=branch, message="Edit", files=files, actor=actor)
