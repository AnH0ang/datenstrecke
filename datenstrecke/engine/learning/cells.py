"""Writes the cells and functions of a marimo notebook as text."""

import inspect
import json
from collections.abc import Callable
from textwrap import indent
from typing import Any

from datenstrecke.engine.learning.columns import matrix
from datenstrecke.engine.learning.model import ModelManifest

START = """\
import marimo

app = marimo.App(width="medium")

"""
END = """\
if __name__ == "__main__":
    app.run()
"""
INPUTS = '''\
def inputs(rows: pl.DataFrame) -> pl.DataFrame:
    """The feature columns in the types that the model learns from."""
    return matrix(rows, FEATURES)
'''


def book_write(
    name: str,
    manifest: ModelManifest,
    *,
    imports: list[str],
    names: dict[str, Any],
    functions: str,
    cells: list[str],
    prepared: bool = True,
) -> str:
    """The notebook of a version. `names` are the constants that the functions use.

    `prepared` says whether the notebook itself makes the table that the estimator learns from.
    """
    dataset, _, fingerprint = manifest.trained_on.partition("@")
    intro = f'''\
mo.md("""
# {name}, version {manifest.version}

How this version was trained. It learned from the snapshot `{fingerprint}` of `{dataset}`.
This notebook reads the current snapshot, so it gives another model once the rows have changed.
""")'''
    setup = [
        *(["from collections.abc import Callable"] if "Callable" in functions else []),
        "from typing import Any",
        "",
        "import marimo as mo",
        *(["import numpy as np"] if "    known = np.unique" in functions else []),
        "import polars as pl",
        *imports,
        "",
        "import datenstrecke as ds",
        "",
        # A text in JSON is one in Python, too, and in the usual quotes.
        *(f"{name} = {json.dumps(value, ensure_ascii=False)}" for name, value in names.items()),
    ]
    parts = [
        "with app.setup:\n" + indent("\n".join(setup), "    ") + "\n",
        cell(intro, hidden=True),
        *([function(matrix), function(INPUTS)] if prepared else []),
        functions,
        *cells,
    ]
    return START + "\n\n".join(parts) + "\n\n" + END


def cell(body: str, *, reads: str = "", gives: str = "", hidden: bool = False) -> str:
    """A cell with the names that it takes from other cells and the ones that it gives to them."""
    head = "@app.cell(hide_code=True)" if hidden else "@app.cell"
    result = f"return ({gives},)" if gives else "return"
    return f"{head}\ndef _({reads}):\n{indent(body.strip(), '    ')}\n    {result}\n"


def function(source: str | Callable) -> str:
    return "@app.function\n" + (source if isinstance(source, str) else inspect.getsource(source))


def call(name: str, arguments: dict[str, Any]) -> str:
    """A call with one argument per line."""
    lines = "".join(f"    {key}={value},\n" for key, value in arguments.items())
    return f"{name}(\n{lines})" if arguments else f"{name}()"


def define(name: str, arguments: str, lines: list[str]) -> str:
    """A function whose imports stand at its top."""
    modules: dict[str, set[str]] = {}
    for line in lines:
        if line.startswith("from "):
            module, found = line.removeprefix("from ").split(" import ")
            modules.setdefault(module, set()).add(found)
    imports = [f"from {module} import {', '.join(sorted(found))}" for module, found in sorted(modules.items())]
    rest = [line for line in lines if not line.startswith("from ")]
    body = indent("\n".join([*imports, *([""] if imports else []), *rest]), "    ")
    return f"def {name}({arguments}) -> Any:\n{body}\n"
