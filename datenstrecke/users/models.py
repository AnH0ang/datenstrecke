import uuid
from typing import TYPE_CHECKING

from django.contrib.auth.models import AbstractUser
from django.db import models

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

    from datenstrecke.access.models import RoleBinding
    from datenstrecke.authentication.models import Token


class User(AbstractUser):
    """A person from the identity provider, or a service account of one project."""

    # Reverse relations and foreign ids, which Django adds at run time.
    bindings: "RelatedManager[RoleBinding]"
    tokens: "RelatedManager[Token]"
    project_id: uuid.UUID | None

    class Kind(models.TextChoices):
        PERSON = "person"
        SERVICE = "service"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    kind = models.CharField(max_length=16, choices=Kind, default=Kind.PERSON)
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.CASCADE, related_name="service_accounts"
    )

    password_changed_at = models.DateTimeField(null=True, blank=True)
    """When the person has chosen the password on the account page or with a link. Empty for the one of a sign-up."""
    password_reset_at = models.DateTimeField(null=True, blank=True)
    """When a link from a mail has replaced the password last. It ends every link from before."""

    usage_allowed = models.BooleanField(null=True, blank=True)
    """Whether the person lets usage data go to the operator's project at PostHog. Empty until they have answered."""
    usage_answered_at = models.DateTimeField(null=True, blank=True)
    """When they have answered last, because a consent has to be proven."""

    token_maker: "User | None" = None
    """For a service account: the person who made the token that a request came with. Only `token_use` sets it, and a
    worker that finishes what the request has started, from a field with the same name."""

    @property
    def label(self) -> str:
        """It goes into messages, so it is one line. People choose their names themselves."""
        name = self.first_name if self.kind == self.Kind.SERVICE else self.get_full_name()
        return " ".join(name.split())[:100] or self.email or self.username

    @property
    def group_names(self) -> list[str]:
        return list(self.groups.values_list("name", flat=True))

    @property
    def pending(self) -> bool:
        """Whether a person was only added by the address so far, and has neither chosen a password nor signed in.

        An account of the Django admin is never pending, because it can do more than anybody who invites. It gets its
        password on the server.
        """
        added = self.kind == self.Kind.PERSON and self.is_active and not (self.is_staff or self.is_superuser)
        return added and self.last_login is None and not self.has_usable_password()

    @property
    def built_in(self) -> bool:
        """Whether it is the account that triggers run as, which every project has."""
        return self.username.endswith("+trigger")
