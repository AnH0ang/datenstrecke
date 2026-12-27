"""Turns the nodes of a library into branches with rules that a person can read."""

from typing import Any

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.ensemble import members_of
from datenstrecke.engine.learning.features import treatment
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded, shown
from datenstrecke.engine.learning.trees.base import BaseTreeReader, Node
from datenstrecke.engine.learning.trees.tree import Branch, Tree


def reader_find(estimator: Any) -> BaseTreeReader | None:
    return next((found for kind in BaseTreeReader.__subclasses__() if (found := kind()).matches(estimator)), None)


def estimator_final(member: Any) -> Any:
    return member[-1] if hasattr(member, "steps") else member


def trees_counted(member: Any) -> int:
    estimator = estimator_final(member)
    reader = reader_find(estimator)
    return reader.count(estimator) if reader else 0


def trees_count(model: Model) -> int:
    """The trees of every member of an ensemble together. 0 for a model that is not made of trees."""
    return sum(trees_counted(member) for member in members_of(model.estimator))


def tree_read(model: Model, number: int = 0, depth: int = 5) -> Tree:
    """One tree of a model, down to a depth. The trees of an ensemble are counted from one member to the next."""
    total = trees_count(model)
    if not total:
        raise StepError(f"{type(estimator_final(model.estimator)).__name__} is not made of trees")
    if not 0 <= number < total:
        raise StepError(f"The model has {total} trees, so there is no tree {number + 1}")
    members, place = members_of(model.estimator), number
    while place >= (count := trees_counted(members[0])):
        members, place = members[1:], place - count
    return member_read(model, members[0], place, depth).model_copy(update={"number": number, "total": total})


def member_read(model: Model, member: Any, number: int, depth: int) -> Tree:
    estimator = estimator_final(member)
    reader = reader_find(estimator)
    assert reader
    nodes, names = reader.nodes(estimator, number), columns_prepared(model, member)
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
    return Tree(nodes=branches, number=number, total=reader.count(estimator), unit=reader.unit)


def columns_prepared(model: Model, member: Any) -> list[str]:
    """The names of the columns that reach the estimator. Empty when a step of the pipeline does not say them."""
    if not hasattr(member, "steps") or len(member) == 1:
        return model.features
    try:
        return [str(name) for name in member[:-1].get_feature_names_out()]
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
