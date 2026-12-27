"""Turns the nodes of a library into branches with rules that a person can read."""

from typing import Any

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.features import treatment
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded, shown
from datenstrecke.engine.learning.trees.base import BaseTreeReader, Node
from datenstrecke.engine.learning.trees.tree import Branch, Tree


def reader_find(estimator: Any) -> BaseTreeReader | None:
    return next((found for kind in BaseTreeReader.__subclasses__() if (found := kind()).matches(estimator)), None)


def estimator_final(model: Model) -> Any:
    return model.estimator[-1] if hasattr(model.estimator, "steps") else model.estimator


def trees_count(model: Model) -> int:
    """0 for a model that is not made of trees."""
    estimator = estimator_final(model)
    reader = reader_find(estimator)
    return reader.count(estimator) if reader else 0


def tree_read(model: Model, number: int = 0, depth: int = 5) -> Tree:
    """One tree of a model, down to a depth."""
    estimator = estimator_final(model)
    reader = reader_find(estimator)
    if reader is None:
        raise StepError(f"{type(estimator).__name__} is not made of trees")
    total = reader.count(estimator)
    if not 0 <= number < total:
        raise StepError(f"The model has {total} trees, so there is no tree {number + 1}")
    nodes, names = reader.nodes(estimator, number), columns_prepared(model)
    branches: list[Branch] = []

    def walk(place: int, parent: int | None, rule: str, left: int) -> None:
        node, here = nodes[place], len(branches)
        branches.append(
            Branch(
                parent=parent,
                rule=rule,
                rows=node.rows,
                value=None if node.value is None else rounded(node.value),
                label=node.label,
                leaf=node.column is None,
            )
        )
        if node.column is not None and left:
            name = names[node.column] if names else f"column {node.column + 1}"
            walk(node.left, here, rule_write(model, name, node, below=True), left - 1)
            walk(node.right, here, rule_write(model, name, node, below=False), left - 1)

    walk(0, None, "", depth)
    return Tree(nodes=branches, number=number, total=total, unit=reader.unit)


def columns_prepared(model: Model) -> list[str]:
    """The names of the columns that reach the estimator. Empty when a step of the pipeline does not say them."""
    if not hasattr(model.estimator, "steps") or len(model.estimator) == 1:
        return model.features
    try:
        return [str(name) for name in model.estimator[:-1].get_feature_names_out()]
    except AttributeError:
        return []


def rule_write(model: Model, name: str, node: Node, *, below: bool) -> str:
    """`plan is basic` for a column that the encoder made of a text, and `spend ≤ 120` for a number."""
    if name not in model.schema:
        # A ColumnTransformer can put the name of the step in front.
        name = name.split("__", 1)[-1]
    if 0 < node.at <= 1 if node.strict else 0 <= node.at < 1:
        if model.schema.get(name) == "Boolean":
            return f"{name} is {'false' if below else 'true'}"
        texts = [feature for feature, kind in model.schema.items() if treatment(feature, type_parse(kind)) == "text"]
        found = max((feature for feature in texts if name.startswith(f"{feature}_")), key=len, default="")
        if found:
            value = name.removeprefix(f"{found}_").replace("infrequent_sklearn", "a rare value")
            return f"{found} is {'not ' if below else ''}{value}"
    signs = "<≥" if node.strict else "≤>"
    return f"{name} {signs[0] if below else signs[1]} {shown(node.at)}"
