from datenstrecke.organizations.models import Organization


def organization_default_ensure() -> Organization:
    """The first one. In the installation of a single company, everything is in it."""
    found = Organization.objects.order_by("created_at").first()
    return found or Organization.objects.create(slug="main", name="Main")
