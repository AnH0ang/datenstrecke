from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.commits import FileWrite, commit_create

PATH = "flows/main.yaml"
CODE = """
  double:
    type: python
    inputs: {orders: orders}
    outputs: {data: doubled}
    code: |
      import polars as pl

      def double(orders: pl.DataFrame) -> pl.DataFrame:
          return orders.with_columns(pl.col("amount") * 2)
"""
"""A transform that holds its code. It goes behind the last one of `FLOW`."""


def folder_of(slug):
    """Where a project has its files."""
    return Project.objects.get(slug=slug).folder


def hash_of(branch="work", path=PATH):
    return next(file.hash for file in repositories.file_list(folder_of("shop"), branch) if file.path == path)


def save(project, actor, text, branch="work", path=PATH, base="now"):
    base = hash_of(branch, path) if base == "now" else base
    files = [FileWrite(path=path, content=text, base_hash=base)]
    return commit_create(project=project, branch=branch, message="Edit", files=files, actor=actor)


def rules_set(project, rules):
    """Write the rules for reviews on `main`, as if they had been published, and start `work` from there again."""
    text = repositories.file_read(project.folder, "main", "datenstrecke.yaml")[0]
    files = {"datenstrecke.yaml": f"{text}review: {{{rules}}}\n"}
    repositories.commit_write(project.folder, "main", files, "Ask for a second person", "Admin", "admin@example.com")
    repositories.branch_delete(project.folder, "work")
    repositories.branch_create(project.folder, "work", "main")
