"""Turns the nodes of a library into branches with rules that a person can read."""

import math
from typing import Any

from datenstrecke.core.exceptions import StepError
from datenstrecke.learning.ensemble import members_of
from datenstrecke.learning.model import Model
from datenstrecke.learning.numbers import rounded, shown
from datenstrecke.learning.preparation import PARTS
from datenstrecke.learning.prepared import categories_prepared, columns_prepared
from datenstrecke.learning.trees.base import BaseTreeReader, Node
from datenstrecke.learning.trees.tree import Branch, Tree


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
    # Some libraries write all of their trees down to count them, so each member is asked once.
    members = [(member, trees_counted(member)) for member in members_of(model.estimator)]
    total = sum(count for _, count in members)
    if not total:
        raise StepError(f"{type(estimator_final(model.estimator)).__name__} is not made of trees")
    if not 0 <= number < total:
        raise StepError(f"The model has {total} trees, so there is no tree {number + 1}")
    before = 0
    for member, count in members:
        if number < before + count:
            nodes, unit = member_read(model, member, number - before, depth)
            return Tree(nodes=nodes, number=number, total=total, unit=unit)
        before += count
    raise AssertionError("One of the members has the tree")


def member_read(model: Model, member: Any, number: int, depth: int) -> tuple[list[Branch], str]:
    """The branches of one tree, by its number in the member, and the unit of its values."""
    estimator = estimator_final(member)
    reader = reader_find(estimator)
    assert reader
    nodes, names = reader.nodes(estimator, number), columns_prepared(member, model.features)
    values = categories_prepared(member)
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
            walk(node.left, here, rule_write(model, name, node, values.get(name, {}), below=True), left - 1)
            walk(node.right, here, rule_write(model, name, node, values.get(name, {}), below=False), left - 1)

    walk(0, None, "", depth)
    return branches, reader.unit


def rule_write(model: Model, name: str, node: Node, values: dict[int, str], *, below: bool) -> str:
    """`plan is basic` for a column that the encoder made of a category, and `spend ≤ 120` for a number.

    `values` says what the numbers of a column stand for when they are categories.
    """
    if name not in model.schema:
        # A ColumnTransformer can put the name of the step in front.
        name = name.split("__", 1)[-1]
    if values:
        left = {*node.among} or {place for place in values if (place < node.at if node.strict else place <= node.at)}
        return f"{name} is {values_said([value for place, value in values.items() if (place in left) == below])}"
    columns = model.columns({}) if model.schema else []
    encodings = {column.name: column.way.encode for column in columns if column.kind == "category"}
    # The longest name, because one feature can be called like the start of another one.
    feature = max((feature for feature in encodings if name.startswith(f"{feature}_")), key=len, default="")
    value = name.removeprefix(f"{feature}_").replace("infrequent_sklearn", "a rare value")
    if encodings.get(name) == "target":
        name = f"{model.target} by {name}"
    elif encodings.get(name) == "frequency":
        name = f"share of {name}"
    elif feature and encodings[feature] == "target":
        name = f"{value} by {feature}"
    elif 0 < node.at <= 1 if node.strict else 0 <= node.at < 1:
        if model.schema.get(name) == "Boolean":
            return f"{name} is {'false' if below else 'true'}"
        if feature:
            return f"{feature} is {'not ' if below else ''}{value}"
    if name.endswith(" (missing)"):
        return f"{name.removesuffix(' (missing)')} is {'not ' if below else ''}missing"
    at = node.at
    if name.endswith(tuple(f" ({part.replace('_', ' ')})" for part in PARTS)):
        # A part of a date is a whole number, and nobody is born in the year 2025.5.
        at = math.ceil(at) if node.strict else math.floor(at)
    signs = "<≥" if node.strict else "≤>"
    return f"{name} {signs[0] if below else signs[1]} {shown(at)}"


def values_said(values: list[str]) -> str:
    """The first few categories in words."""
    said = [*values[:3], f"{len(values) - 3} others"] if len(values) > 4 else values
    return " or ".join(filter(None, [", ".join(said[:-1]), said[-1]])) if said else "something else"
