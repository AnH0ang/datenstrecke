from typing import Any

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import Server


def project_get(api: Server) -> dict[str, Any]:
    """The project, its branches, and the last run, failing checks and waiting approvals of `main`. Start here."""
    project = api.overview()
    branches = api.get("branches")["branches"]
    return {
        **picked(project, "slug", "description", "health"),
        "branches": [picked(branch, "name", "protected", "ahead", "behind", "last_built_at") for branch in branches],
    }
