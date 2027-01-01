from datenstrecke.access.models import Role


def role_list(*, level: str = "project") -> list[Role]:
    """The roles that can be given in a project, in an organisation or on the instance. A larger place has those of the
    smaller ones as well."""
    levels = ("project", "organization", "instance")
    allowed = levels[: levels.index(level) + 1]
    return [
        role for role in Role.objects.exclude(name="trigger").order_by("-preset", "created_at") if role.level in allowed
    ]
