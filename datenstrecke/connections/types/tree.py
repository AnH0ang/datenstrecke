"""JSON as a tree, and the paths that lead to its parts, such as `data.items`."""

from collections.abc import Iterator
from typing import Any, NamedTuple

from datenstrecke.core.exceptions import DefinitionError


class Branch(NamedTuple):
    path: str
    rows: int


def tree_pick(tree: Any, path: str) -> Any:
    """What a path leads to, or None. A name can hold dots itself, such as `@odata.nextLink`."""
    if not path:
        return tree
    if isinstance(tree, dict):
        if path in tree:
            return tree[path]
        name, _, rest = path.partition(".")
        return tree_pick(tree.get(name), rest) if rest else None
    if isinstance(tree, list):
        name, _, rest = path.partition(".")
        return tree_pick(tree[int(name)], rest) if name.isdecimal() and int(name) < len(tree) else None
    return None


def tree_has(tree: Any, path: str) -> bool:
    """Whether the path leads somewhere, also when that is null."""
    parent, _, name = path.rpartition(".")
    around = tree_pick(tree, parent)
    return tree_pick(tree, path) is not None or (isinstance(around, dict) and name in around)


def tree_put(tree: dict[str, Any], path: str, value: Any) -> dict[str, Any]:
    """A copy with a value at a path. What is not there yet is made on the way."""
    name, _, rest = path.partition(".")
    if path in tree or not rest:
        return {**tree, path: value}
    inside = tree.get(name)
    return {**tree, name: tree_put(inside if isinstance(inside, dict) else {}, rest, value)}


def branches_find(tree: Any, path: str = "", depth: int = 4) -> Iterator[Branch]:
    """Every list that is not inside another one, with its length."""
    if isinstance(tree, list):
        yield Branch(path, len(tree))
    elif isinstance(tree, dict) and depth:
        for name, part in tree.items():
            yield from branches_find(part, f"{path}.{name}" if path else name, depth - 1)


def complains(tree: Any) -> bool:
    """Whether an answer says that something went wrong, as GraphQL does it beside the data that is null."""
    return isinstance(tree, dict) and any(tree.get(name) for name in ("errors", "error"))


def rows_pick(tree: Any, path: str) -> list[dict[str, Any]]:
    """The rows at a path. An object is one row, and a plain value is a row with the column `value`."""
    if path and not tree_has(tree, path):
        found = [branch.path or "the answer itself" for branch in branches_find(tree)]
        known = f"The lists in it: {', '.join(found)}" if found else "It holds no list"
        raise DefinitionError(f"The answer has no {path}. {known}", field="request.rows")
    found = tree_pick(tree, path)
    items = found if isinstance(found, list) else [found] if found not in (None, {}) else []
    return [item if isinstance(item, dict) else {"value": item} for item in items]
