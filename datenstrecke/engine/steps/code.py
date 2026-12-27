"""Which code a step depends on."""

import ast
from collections.abc import Mapping

from datenstrecke.engine.hashing import digest
from datenstrecke.engine.steps.function import module_name


def code_hash(files: Mapping[str, str], reference: str) -> str:
    """A hash over the syntax trees of a step's module and of every project module it imports."""
    modules = {module_name(path): text for path, text in files.items() if path.endswith(".py")}
    pending, seen = [reference.split(":", maxsplit=1)[0]], {}
    while pending:
        name = pending.pop()
        if name in seen or name not in modules:
            continue
        try:
            tree = ast.parse(modules[name])
        except SyntaxError:
            seen[name] = modules[name]
            continue
        seen[name] = ast.dump(tree)
        for item in ast.walk(tree):
            if isinstance(item, ast.Import):
                pending += [alias.name for alias in item.names]
            elif isinstance(item, ast.ImportFrom):
                parent = name.split(".")[: -item.level] if item.level else []
                base = ".".join([*parent, *([item.module] if item.module else [])])
                pending += [base, *(f"{base}.{alias.name}" for alias in item.names)]
    return digest(repr(sorted(seen.items())))
