from importlib.metadata import version

from django.conf import settings

from datenstrecke.releases.models import Release


def release_newer() -> Release | None:
    """The newest release, if it is newer than the one that runs here."""

    def parts(text: str) -> list[int]:
        return [int(part) for part in text.split(".")[:3]]

    newest = Release.objects.first() if settings.DATENSTRECKE_RELEASE_CHECK else None
    return newest if newest and parts(newest.version) > parts(version("datenstrecke")) else None
