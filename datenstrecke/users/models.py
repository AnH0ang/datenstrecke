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

    token_maker: "User | None" = None
    """For a service account: the person who made the token that a request came with. Only `token_use` sets it, and a
    worker that finishes what the request has started, from a field with the same name."""

    @property
    def label(self) -> str:
        if self.kind == self.Kind.SERVICE:
            return self.first_name
        return self.get_full_name() or self.email or self.username

    @property
    def group_names(self) -> list[str]:
        return list(self.groups.values_list("name", flat=True))

    @property
    def built_in(self) -> bool:
        """Whether it is the account that triggers run as, which every project has."""
        return self.username.endswith("+trigger")
