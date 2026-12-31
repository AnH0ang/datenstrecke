import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from encrypted_fields.fields import EncryptedCharField

from datenstrecke.common.models import BaseModel
from datenstrecke.organizations.models import Organization

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

    from datenstrecke.assistant.models import Conversation, LanguageModel
    from datenstrecke.connections.models import Channel, Connection
    from datenstrecke.runs.models import Alert, CheckResult, Pointer, Run, Snapshot, TriggerState, TriggerWebhook

MAIN = "main"
PROD = "prod"


class Project(BaseModel):
    """A git repository. The unit of collaboration and access."""

    class RemoteKind(models.TextChoices):
        """Whose API takes the checks of a commit. Without one, only the branches are kept the same."""

        AUTO = "", "By the address"
        GITHUB = "github", "GitHub"
        GITLAB = "gitlab", "GitLab"
        GITEA = "gitea", "Gitea or Forgejo"
        NONE = "none", "Another one"

    # Reverse relations, which Django adds at run time.
    alerts: "RelatedManager[Alert]"
    branch_approvals: "RelatedManager[BranchApproval]"
    channels: "RelatedManager[Channel]"
    check_results: "RelatedManager[CheckResult]"
    connections: "RelatedManager[Connection]"
    conversations: "RelatedManager[Conversation]"
    language_models: "RelatedManager[LanguageModel]"
    pointers: "RelatedManager[Pointer]"
    remote_branches: "RelatedManager[RemoteBranch]"
    review_requests: "RelatedManager[ReviewRequest]"
    runs: "RelatedManager[Run]"
    snapshots: "RelatedManager[Snapshot]"
    trigger_states: "RelatedManager[TriggerState]"
    trigger_webhooks: "RelatedManager[TriggerWebhook]"
    organization_id: uuid.UUID

    slug = models.CharField(
        max_length=64,
        unique=True,
        validators=[RegexValidator(r"^[a-z][a-z0-9_-]*$", "Use lower-case letters, digits, - and _")],
    )
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="projects")
    description = models.CharField(max_length=500, blank=True)
    """Copied from the manifest on `main`, so that a list of projects reads no repository."""
    remote_url = models.CharField(max_length=500, blank=True)
    remote_token = EncryptedCharField(max_length=1000, blank=True, null=True)
    remote_kind = models.CharField(max_length=8, choices=RemoteKind, default=RemoteKind.AUTO, blank=True)
    remote_pull = models.BooleanField(default=False)
    """Whether the commits of the git host come here as well. Otherwise the branches are only sent there."""
    remote_synced_at = models.DateTimeField(null=True, blank=True)
    remote_error = models.CharField(max_length=500, blank=True)
    keep_snapshots = models.PositiveIntegerField(default=5)
    keep_days = models.PositiveIntegerField(default=7)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    demo = models.BooleanField(default=False)
    """Whether a newcomer looks around in it. Each person has one at most."""
    named_folder = models.CharField(max_length=64, blank=True, editable=False)
    """Projects from before version 0.8 keep their files under their name."""

    def __str__(self) -> str:
        return self.slug

    @property
    def folder(self) -> str:
        """The name of its folders on every volume and in the store, and of its workspace in MLflow.

        It is the id, because nobody chooses that. A name that is free again would lead to what the last one left.
        """
        return self.named_folder or self.id.hex

    @property
    def space(self) -> str:
        """Where its Python packages are, which it shares with the other projects of its organisation."""
        return self.organization_id.hex

    @property
    def data_folder(self) -> Path:
        """The folder of the project on the server's own volume: uploads and `local` connections."""
        return settings.LOCAL_DATA_DIR / self.folder


class RemoteBranch(BaseModel):
    """What the last look at the git host said about a branch, if there is anything to say."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="remote_branches")
    name = models.CharField(max_length=255)
    problem = models.CharField(max_length=500, blank=True)
    """Why the branch is not the same here and there. Empty when it is."""
    seen = models.CharField(max_length=90, blank=True)
    """The commits here and there that the problem is about. As long as they stay, nobody tries again."""
    checked = models.CharField(max_length=40, blank=True)
    """The last commit that was checked for the git host."""
    check_error = models.CharField(max_length=500, blank=True)
    """Why the git host did not take the result."""

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "name"], name="remote_branch_unique")]

    @property
    def text(self) -> str:
        """Everything that a person should know about it."""
        return self.problem or self.check_error


class MergeRequest(BaseModel):
    """Title and description of what a branch brings to `main`. One is open per branch."""

    class Status(models.TextChoices):
        OPEN = "open"
        MERGED = "merged"
        CLOSED = "closed"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="merge_requests")
    branch = models.CharField(max_length=128)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=8, choices=Status, default=Status.OPEN)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    merged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    merged_commit = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "branch"], condition=models.Q(status="open"), name="merge_request_one_open"
            )
        ]


class BranchApproval(BaseModel):
    """Somebody has looked at a branch and wants it published. That counts for one commit: a newer one needs another."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="branch_approvals")
    branch = models.CharField(max_length=128)
    commit = models.CharField(max_length=40)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    comment = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "branch", "commit", "reviewer"], name="branch_approval_one_per_reviewer"
            )
        ]


class ReviewRequest(BaseModel):
    """Somebody was asked to look at a branch. It is open until they answer, and goes away with the branch."""

    class Answer(models.TextChoices):
        NONE = "", "Waiting"
        APPROVED = "approved"
        CHANGES = "changes"
        """Something has to be different first."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="review_requests")
    branch = models.CharField(max_length=128)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    asked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    asked_at = models.DateTimeField()
    message = models.TextField(blank=True)
    answer = models.CharField(max_length=8, choices=Answer, default=Answer.NONE, blank=True)
    comment = models.TextField(blank=True)
    commit = models.CharField(max_length=40, blank=True)
    """What the answer is about."""
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "branch", "reviewer"], name="review_request_once")]


def branch_of(environment: str) -> str:
    """`prod` follows `main`. Every other environment is named after its branch."""
    return MAIN if environment == PROD else environment


def environment_of(branch: str) -> str:
    return PROD if branch == MAIN else branch
