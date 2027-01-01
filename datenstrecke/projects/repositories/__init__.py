"""pygit2 on bare repositories. Nothing else in the server touches git.

Everybody else imports `repositories` and calls what is listed here, such as `repositories.branch_create`. A service can
have the same name: `branch_create` of the service checks the rules first, and this one only writes."""

from datenstrecke.projects.repositories.branches import (
    branch_check,
    branch_create,
    branch_delete,
    branch_exists,
    branch_get,
    branch_list,
    branch_move,
)
from datenstrecke.projects.repositories.commits import (
    commit_get,
    commit_known,
    commit_list,
    commit_list_ahead,
    commit_list_past,
    contained,
    continues,
    merge_base,
    related,
)
from datenstrecke.projects.repositories.files import checkout, commit_undone, file_list, file_read, files_read
from datenstrecke.projects.repositories.folders import (
    repository_copy,
    repository_create,
    repository_delete,
    repository_path,
)
from datenstrecke.projects.repositories.merging import merge, merge_preview, text_merge
from datenstrecke.projects.repositories.records import Branch, Commit, File, Merged
from datenstrecke.projects.repositories.remotes import (
    AGREED,
    INCOMING,
    head_set,
    heads_under,
    remote_fetch,
    remote_heads,
    remote_push,
    repository_clone,
)
from datenstrecke.projects.repositories.writing import NOBODY, SYNC, commit_revert, commit_write

__all__ = [
    "AGREED",
    "INCOMING",
    "NOBODY",
    "SYNC",
    "Branch",
    "Commit",
    "File",
    "Merged",
    "branch_check",
    "branch_create",
    "branch_delete",
    "branch_exists",
    "branch_get",
    "branch_list",
    "branch_move",
    "checkout",
    "commit_get",
    "commit_known",
    "commit_list",
    "commit_list_ahead",
    "commit_list_past",
    "commit_revert",
    "commit_undone",
    "commit_write",
    "contained",
    "continues",
    "file_list",
    "file_read",
    "files_read",
    "head_set",
    "heads_under",
    "merge",
    "merge_base",
    "merge_preview",
    "related",
    "remote_fetch",
    "remote_heads",
    "remote_push",
    "repository_clone",
    "repository_copy",
    "repository_create",
    "repository_delete",
    "repository_path",
    "text_merge",
]
