import uuid

from django.db import models
from django.utils import timezone
from encrypted_fields.fields import EncryptedCharField

from datenstrecke.common.models import BaseModel
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


class Invitation(BaseModel):
    """A link with which a person makes the account that somebody gave a role to. It goes away with the role."""

    binding = models.ForeignKey("access.RoleBinding", on_delete=models.CASCADE, related_name="invitations")
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    shown = models.BooleanField(default=False)
    """Whether `created_by`, an administrator of the instance, has seen the link, because no mail took it along."""


class SecondFactor(BaseModel):
    """The authenticator app of a person, whose codes the sign-in with a password asks for."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="second_factor")
    key = EncryptedCharField(max_length=64)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    """When a first code has shown that the app knows the key. Before that, nobody is asked for one."""
    last_step = models.PositiveBigIntegerField(default=0)
    """The half minute whose code was used last. A code works once, and none from before it works any more."""
    recovery_codes = models.JSONField(default=list, blank=True)
    """The hashes of those that are left."""
    failures = models.PositiveSmallIntegerField(default=0)
    """Wrong codes since the last good one or the last pause."""
    pauses = models.PositiveSmallIntegerField(default=0)
    """How often there were too many of them since the last good one. Each pause is twice as long as the one before."""
    blocked_until = models.DateTimeField(null=True, blank=True)


class SignInCode(BaseModel):
    """With it, a browser hands its sign-in over to the desktop app. It works once."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sign_in_codes")
    digest = models.CharField(max_length=64, unique=True)
    challenge = models.CharField(max_length=43)
    """The hash of a secret that only the app knows which has asked. Another program can claim the links of the app and
    get the code that way, but it cannot use it."""
    expires_at = models.DateTimeField()


class Token(BaseModel):
    """A key for the CLI or CI. It carries a subset of its owner's scopes in one project."""

    project_id: uuid.UUID

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tokens")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tokens")
    name = models.CharField(max_length=64)
    prefix = models.CharField(max_length=12)
    digest = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField()
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    """The person who made it, also with a token. Empty for a token from before this was recorded."""

    @property
    def expired(self) -> bool:
        return self.expires_at <= timezone.now()
