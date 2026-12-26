"""A node as Polars code. The result is a valid Python step."""

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.nodes import Node
from datenstrecke.engine.nodes.query import Query
from datenstrecke.engine.nodes.sql import Sql
from datenstrecke.engine.ops.base import identifier


def node_export(name: str, node: Node, context: Context) -> str:
    if isinstance(node, Query):
        first = identifier(node.input)
        arguments = sorted({identifier(reference) for reference in node.references().values()})
        lines = [f"    lf = {first}", *(f"    lf = lf.{op.export(context)}" for op in node.ops), "    return lf"]
    elif isinstance(node, Sql):
        arguments = list(node.inputs)
        tables = ", ".join(f"{argument!r}: {argument}" for argument in arguments)
        query = context.render(node.query).strip().replace('"""', '\\"\\"\\"')
        body = "\n".join(f"        {line}" for line in query.splitlines())
        lines = [f'    query = """\n{body}\n    """', f"    return pl.SQLContext({{{tables}}}).execute(query)"]
    else:
        raise DefinitionError(f"{name} is a {node.type} node. Only query and sql nodes export to code")
    signature = ", ".join(f"{argument}: pl.LazyFrame" for argument in arguments)
    return "\n".join(["import polars as pl", "", "", f"def {name}({signature}) -> pl.LazyFrame:", *lines, ""])
