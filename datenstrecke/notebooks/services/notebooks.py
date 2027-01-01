from datenstrecke.projects.models import Project
from datenstrecke.projects.services.commits import FileWrite, commit_create, path_check
from datenstrecke.users.models import User

EMPTY = """import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    import datenstrecke as ds

    return ds, mo


@app.cell
def _({arguments}):
    {body}
    return


if __name__ == "__main__":
    app.run()
"""


def notebook_create(*, project: Project, branch: str, name: str, dataset: str, actor: User) -> str:
    """A new notebook, empty or with a dataset already loaded."""
    path = path_check(f"notebooks/{name.removesuffix('.py')}.py")
    body = f'ds.dataset("{dataset}").collect()' if dataset else f'mo.md("# {name}")'
    text = EMPTY.format(arguments="ds" if dataset else "mo", body=body)
    files = [FileWrite(path=path, content=text)]
    commit_create(project=project, branch=branch, message=f"Add the notebook {name}", files=files, actor=actor)
    return path
