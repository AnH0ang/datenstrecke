from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import MAIN, Branch, Server


def project_get(api: Server, branch: Branch = MAIN) -> dict[str, Any]:
    """The project, its branches, and the last run, failing checks and waiting approvals of `main`. Start here.

    `rules` is the AGENTS.md of the branch: how this project names and builds things. Follow it in what you change.
    """
    project = api.overview()
    branches = api.get("branches")["branches"]
    return {
        **picked(project, "slug", "description", "health"),
        "branches": [picked(item, "name", "protected", "ahead", "behind", "last_built_at") for item in branches],
        **rules_read(api, branch),
    }


def rules_read(api: Server, branch: str) -> dict[str, Any]:
    """The rules of the project for agents. Without them, the rest of the project is still worth knowing."""
    try:
        found = api.get("agents-file", ref=branch)
    except ToolError as error:
        return {"rules_unknown": str(error)}
    missing = f"These are the first of {found['size']} characters. file_get gives all of AGENTS.md"
    rules = {"rules": found["text"], "rules_cut": missing if found["cut"] else ""}
    return picked(rules, "rules", "rules_cut")
