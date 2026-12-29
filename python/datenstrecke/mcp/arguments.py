"""What the arguments of several tools have in common."""

from typing import Annotated, Any

from mcp.server.mcpserver import Context, Resolve
from pydantic import Field

from datenstrecke.mcp.api import Api

MAIN = "main"


def api_of(context: Context[Api, Any]) -> Api:
    return context.request_context.lifespan_context


def environment_of(branch: str) -> str:
    """Tools name a branch only. Its environment has the same name, except for that of `main`."""
    return "prod" if branch == MAIN else branch


Server = Annotated[Api, Resolve(api_of)]
"""Filled in by the server. An agent does not see this argument."""

Branch = Annotated[str, Field(description="A branch. `main` is production")]
Texts = Annotated[
    dict[str, str],
    Field(description="Flow files and the manifest as they would be saved, by path, to try them without a commit"),
]
Targets = Annotated[
    list[str],
    Field(
        description="Datasets, transforms or flow files. With a plus at its end, as in customers+, one also stands for "
        "everything that comes from it. Empty stands for everything that is stale"
    ),
]
Params = Annotated[dict[str, str], Field(description="Values for parameters of the manifest, for this time only")]
RunDate = Annotated[str | None, Field(description="Logical date, as 2026-12-26. Today if left out")]
