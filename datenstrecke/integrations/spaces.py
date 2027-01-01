from pathlib import Path

from django.conf import settings


def space_folder(space: str) -> Path:
    """What the projects of one organisation share on a worker: installed packages and compiled modules."""
    return settings.ENVIRONMENTS_DIR / "spaces" / space
