from collections.abc import Iterable
from fnmatch import fnmatchcase

from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils.translation import gettext_noop


class Scope(models.TextChoices):
    """Scope names are API. They are added and deprecated, never renamed."""

    PROJECT_READ = "project:read", _("See the project and its settings")
    PROJECT_UPDATE = "project:update", _("Change project settings")
    PROJECT_DELETE = "project:delete", _("Delete the project")
    FLOW_READ = "flow:read", _("Read files, the graph and diffs")
    FLOW_WRITE = "flow:write", _("Commit YAML files to unprotected branches")
    CODE_WRITE = "code:write", _("Commit Python files, code in flows, notebooks and dependencies")
    FLOW_PUBLISH = "flow:publish", _("Merge into main")
    FLOW_RUN = "flow:run", _("Start builds")
    RUN_READ = "run:read", _("See runs, plans and logs")
    RUN_CANCEL = "run:cancel", _("Cancel runs")
    RUN_APPROVE = "run:approve", _("Approve or reject waiting snapshots")
    DATASET_READ = (
        "dataset:read",
        _("See schemas, statistics, correlations, check results, lineage and reports for viewers"),
    )
    DATASET_PREVIEW = "dataset:preview", _("See rows, draw charts and run queries")
    DATASET_EXPORT = "dataset:export", _("Download whole snapshots and the results of queries")
    MODEL_READ = "model:read", _("See model versions and metrics")
    MODEL_WRITE = "model:write", _("Write notes, tags and the card of a model")
    MODEL_PROMOTE = "model:promote", _("Move a model pointer forward or back")
    NOTEBOOK_RUN = "notebook:run", _("Open notebook sessions")
    TRIGGER_WRITE = "trigger:write", _("Pause and resume triggers, and make the addresses that start them")
    CONNECTION_READ = "connection:read", _("See connection names and non-secret settings")
    CONNECTION_USE = "connection:use", _("Run builds that read or write through connections")
    CONNECTION_WRITE = "connection:write", _("Create and change connections and their secrets")
    ASSISTANT_USE = "assistant:use", _("Chat with the assistant, which sends parts of the project to a language model")
    MEMBER_READ = "member:read", _("See role bindings")
    MEMBER_WRITE = "member:write", _("Change role bindings")
    TOKEN_WRITE = "token:write", _("Create and revoke tokens and service accounts")
    AUDIT_READ = "audit:read", _("Read the audit log")
    PROJECT_CREATE = "project:create", _("Create projects")
    ORGANIZATION_READ = "organization:read", _("See an organization, its members and what it uses")
    ORGANIZATION_UPDATE = "organization:update", _("Rename an organization and change its members")
    ROLE_WRITE = "role:write", _("Create and change custom roles")
    POOL_WRITE = "pool:write", _("Name and describe pools")
    INSTANCE_ADMIN = "instance:admin", _("Administer the instance")


def scope_matches(*, scope: str, patterns: Iterable[str]) -> bool:
    return any(fnmatchcase(scope, pattern) for pattern in patterns)


INSTANCE_SCOPES = {Scope.ROLE_WRITE, Scope.POOL_WRITE, Scope.INSTANCE_ADMIN}

ORGANIZATION_SCOPES = {Scope.PROJECT_CREATE, Scope.ORGANIZATION_READ, Scope.ORGANIZATION_UPDATE}
"""They mean nothing in a single project."""

ENVIRONMENT_SCOPES = {
    Scope.FLOW_RUN,
    Scope.RUN_READ,
    Scope.RUN_CANCEL,
    Scope.RUN_APPROVE,
    Scope.DATASET_READ,
    Scope.DATASET_PREVIEW,
    Scope.DATASET_EXPORT,
    Scope.MODEL_READ,
    Scope.MODEL_PROMOTE,
    Scope.NOTEBOOK_RUN,
    Scope.CONNECTION_USE,
}

VIEWER = [
    Scope.PROJECT_READ,
    Scope.FLOW_READ,
    Scope.RUN_READ,
    Scope.DATASET_READ,
    Scope.MODEL_READ,
    Scope.CONNECTION_READ,
    Scope.MEMBER_READ,
]
ANALYST = [
    *VIEWER,
    Scope.FLOW_WRITE,
    Scope.MODEL_WRITE,
    Scope.FLOW_RUN,
    Scope.RUN_CANCEL,
    Scope.DATASET_PREVIEW,
    Scope.CONNECTION_USE,
    Scope.ASSISTANT_USE,
]

# Setup writes them to the database in English. `Role.about` translates them.
PRESET_ROLES: dict[str, tuple[str, list[str]]] = {
    "viewer": (gettext_noop("Sees everything but rows and secrets"), [*VIEWER]),
    "analyst": (gettext_noop("Builds flows without code"), [*ANALYST]),
    "developer": (
        gettext_noop("Writes code and notebooks as well"),
        [*ANALYST, Scope.CODE_WRITE, Scope.NOTEBOOK_RUN, Scope.DATASET_EXPORT],
    ),
    "operator": (
        gettext_noop("Publishes, approves and keeps prod healthy"),
        [
            *VIEWER,
            Scope.FLOW_PUBLISH,
            Scope.FLOW_RUN,
            Scope.RUN_CANCEL,
            Scope.RUN_APPROVE,
            Scope.MODEL_WRITE,
            Scope.MODEL_PROMOTE,
            Scope.TRIGGER_WRITE,
            Scope.DATASET_PREVIEW,
            Scope.CONNECTION_USE,
            Scope.ASSISTANT_USE,
        ],
    ),
    "admin": (
        gettext_noop("Every scope of a project"),
        [scope for scope in Scope if scope not in INSTANCE_SCOPES | ORGANIZATION_SCOPES],
    ),
    "project-creator": (gettext_noop("Creates projects"), [Scope.PROJECT_CREATE]),
    "organization-member": (
        gettext_noop("Sees an organization and creates projects in it"),
        [Scope.ORGANIZATION_READ, Scope.PROJECT_CREATE],
    ),
    "organization-admin": (
        gettext_noop("Every scope in an organization and in all of its projects"),
        [scope for scope in Scope if scope not in INSTANCE_SCOPES],
    ),
    "instance-admin": (gettext_noop("Every scope on the instance and in every project"), ["*"]),
    "trigger": (gettext_noop("What the built-in trigger account needs"), [Scope.FLOW_RUN, Scope.CONNECTION_USE]),
}
