from typing import Annotated, Any

from pydantic import BaseModel, Field

from datenstrecke.mcp.answers import picked
from datenstrecke.mcp.arguments import MAIN, Branch, Server


class FileEdit(BaseModel):
    path: str = Field(description="Such as flows/features.yaml")
    content: str | None = Field(description="The whole text of the file. null deletes it")
    base_hash: str | None = Field(
        default=None, description="The hash that file_get gave for the version you edited. Leave it out for a new file"
    )


def file_list(api: Server, branch: Branch = MAIN) -> dict[str, Any]:
    """The paths of all files on a branch."""
    listing = api.get("files", ref=branch)
    return {"commit": listing["commit"], "files": [picked(file, "path", "size") for file in listing["files"]]}


def file_get(api: Server, path: str, branch: Branch = MAIN) -> dict[str, Any]:
    """The text of a file, and the hash that commit_create needs to change it."""
    return api.get("files", *path.split("/"), ref=branch)


def commit_create(
    api: Server,
    branch: Branch,
    files: Annotated[list[FileEdit], Field(min_length=1)],
    message: Annotated[str, Field(description="What changed and why, in one line")],
) -> dict[str, Any]:
    """Save files to a branch as one commit. `main` refuses commits.

    An error in a saved file refuses the whole commit. The code `stale_file` means that somebody changed the file
    after you read it: read it again and repeat your edit on the new text. YAML is stored in one canonical style,
    and the answer holds the text of a file that was stored differently from what you sent.
    """
    sent = {file.path: file.content for file in files}
    body = {"branch": branch, "message": message, "files": [file.model_dump() for file in files]}
    commit = api.post("commits", body=body)
    stored = [
        picked(file, "path", "hash", *(["content"] if file["content"] != sent[file["path"]] else []))
        for file in commit["files"]
    ]
    return {**picked(commit, "commit", "changed"), "files": stored}
