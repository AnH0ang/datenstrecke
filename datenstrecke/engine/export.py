"""A transform as Polars code. The result is a valid Python step: its arguments are the input ports."""

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.transforms import DATA, Transform
from datenstrecke.engine.transforms.query import Query
from datenstrecke.engine.transforms.sql import Sql


def transform_export(name: str, transform: Transform, context: Context) -> str:
    arguments = list(transform.inputs)
    if isinstance(transform, Query):
        lines = [f"    lf = {DATA}", *(f"    lf = lf.{op.export(context)}" for op in transform.ops), "    return lf"]
    elif isinstance(transform, Sql):
        tables = ", ".join(f"{argument!r}: {argument}" for argument in arguments)
        query = context.render(transform.query).strip().replace('"""', '\\"\\"\\"')
        body = "\n".join(f"        {line}" for line in query.splitlines())
        lines = [f'    query = """\n{body}\n    """', f"    return pl.SQLContext({{{tables}}}).execute(query)"]
    else:
        raise DefinitionError(f"{name} is a {transform.type} transform. Only query and sql transforms export to code")
    signature = ", ".join(f"{argument}: pl.LazyFrame" for argument in arguments)
    return "\n".join(["import polars as pl", "", "", f"def {name}({signature}) -> pl.LazyFrame:", *lines, ""])
